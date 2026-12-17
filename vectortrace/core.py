"""Strict telemetry ingestion and time-aware trip analysis (SI units internally)."""

from __future__ import annotations

import csv
import io
import math
from dataclasses import asdict, dataclass
from typing import Iterable


class TelemetryError(ValueError):
    """An input or configuration error safe to communicate to the user."""


@dataclass(frozen=True, slots=True)
class Sample:
    timestamp_s: float
    speed_kph: float
    rpm: float | None = None
    latitude: float | None = None
    longitude: float | None = None


@dataclass(frozen=True, slots=True)
class Config:
    braking_mps2: float = 3.0
    acceleration_mps2: float = 2.5
    speed_threshold_kph: float = 80.0
    min_event_s: float = 0.5
    max_gap_s: float = 3.0
    stopped_kph: float = 1.0

    def __post_init__(self) -> None:
        for key, value in asdict(self).items():
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TelemetryError(f"{key} must be a number.")
            if not math.isfinite(value) or value <= 0:
                raise TelemetryError(f"{key} must be finite and greater than zero.")
        if self.stopped_kph >= self.speed_threshold_kph:
            raise TelemetryError("Stopped-speed threshold must be below the speed threshold.")


REQUIRED = {"timestamp_s", "speed_kph"}
MAX_ROWS = 100_000


def _number(value: str | None, row: int, name: str, *, optional: bool = False) -> float | None:
    if value is None or value.strip() == "":
        if optional:
            return None
        raise TelemetryError(f"Row {row}: missing {name}.")
    try:
        result = float(value)
    except ValueError:
        raise TelemetryError(f"Row {row}: {name} must be numeric.") from None
    if not math.isfinite(result):
        raise TelemetryError(f"Row {row}: {name} must be finite.")
    return result


def parse_csv(raw: str) -> list[Sample]:
    """Parse CSV, rejecting ambiguous timestamps, invalid values and excessive row counts."""
    reader = csv.DictReader(io.StringIO(raw.lstrip("\ufeff")), strict=True)
    samples: list[Sample] = []
    try:
        fields = reader.fieldnames or []
        if not REQUIRED.issubset(fields):
            raise TelemetryError("Required CSV headers: timestamp_s, speed_kph.")
        if len(set(fields)) != len(fields):
            raise TelemetryError("Duplicate CSV header.")
        if ("latitude" in fields) != ("longitude" in fields):
            raise TelemetryError("Latitude and longitude headers must be supplied together.")
        for row_number, row in enumerate(reader, start=2):
            if len(samples) >= MAX_ROWS:
                raise TelemetryError(f"CSV exceeds the {MAX_ROWS:,}-sample limit.")
            if None in row:
                raise TelemetryError(f"Row {row_number}: more values than headers.")
            t = _number(row.get("timestamp_s"), row_number, "timestamp_s")
            speed = _number(row.get("speed_kph"), row_number, "speed_kph")
            rpm = _number(row.get("rpm"), row_number, "rpm", optional=True)
            lat = _number(row.get("latitude"), row_number, "latitude", optional=True)
            lon = _number(row.get("longitude"), row_number, "longitude", optional=True)
            assert t is not None and speed is not None
            if t < 0 or speed < 0 or (rpm is not None and rpm < 0):
                raise TelemetryError(f"Row {row_number}: time, speed and RPM must be non-negative.")
            if samples and t <= samples[-1].timestamp_s:
                raise TelemetryError(f"Row {row_number}: timestamps must be strictly increasing.")
            if (lat is None) != (lon is None):
                raise TelemetryError(f"Row {row_number}: latitude and longitude must appear together.")
            if lat is not None and lon is not None and not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise TelemetryError(f"Row {row_number}: coordinates are outside valid ranges.")
            samples.append(Sample(t, speed, rpm, lat, lon))
    except csv.Error as error:
        raise TelemetryError(f"Malformed CSV: {error}") from None
    if len(samples) < 2:
        raise TelemetryError("At least two samples are required.")
    return samples


def samples_to_csv(samples: Iterable[Sample]) -> str:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=list(Sample.__dataclass_fields__), lineterminator="\n")
    writer.writeheader()
    writer.writerows(asdict(sample) for sample in samples)
    return output.getvalue()


@dataclass(slots=True)
class Event:
    kind: str
    start_s: float
    end_s: float
    peak: float
    unit: str

    @property
    def duration_s(self) -> float:
        return self.end_s - self.start_s

    def to_dict(self) -> dict:
        return {**asdict(self), "duration_s": round(self.duration_s, 3)}


class _EventTracker:
    """Merge adjacent qualifying intervals; close at interruptions or missing data."""

    def __init__(self, kind: str, unit: str, minimum_s: float):
        self.kind, self.unit, self.minimum_s = kind, unit, minimum_s
        self.active: Event | None = None
        self.events: list[Event] = []

    def step(self, start: float, end: float, value: float | None) -> None:
        if value is None:
            self.close()
        elif self.active is not None:
            self.active.end_s = end
            if abs(value) > abs(self.active.peak):
                self.active.peak = value
        else:
            self.active = Event(self.kind, start, end, value, self.unit)

    def close(self) -> None:
        if self.active and self.active.duration_s + 1e-9 >= self.minimum_s:
            self.events.append(self.active)
        self.active = None


def analyze(samples: list[Sample], config: Config = Config()) -> dict:
    """Analyze contiguous observations. Never bridge gaps or infer unobserved distance."""
    if len(samples) < 2:
        raise TelemetryError("At least two samples are required.")
    trackers = {
        "hard_braking": _EventTracker("hard_braking", "m/s²", config.min_event_s),
        "hard_acceleration": _EventTracker("hard_acceleration", "m/s²", config.min_event_s),
        "speed_threshold": _EventTracker("speed_threshold", "km/h", config.min_event_s),
    }
    elapsed = samples[-1].timestamp_s - samples[0].timestamp_s
    observed_s = distance_km = stopped_s = 0.0
    gap_count = 0
    gaps: list[dict] = []
    series = [{**asdict(samples[0]), "acceleration_mps2": None, "gap_before": False}]
    for prev, current in zip(samples, samples[1:]):
        dt = current.timestamp_s - prev.timestamp_s
        if dt <= 0:
            raise TelemetryError("Timestamps must be strictly increasing.")
        gap = dt > config.max_gap_s
        accel = None
        if gap:
            gap_count += 1
            gaps.append({"start_s": prev.timestamp_s, "end_s": current.timestamp_s, "duration_s": dt})
            for tracker in trackers.values():
                tracker.close()
        else:
            observed_s += dt
            midpoint_speed = prev.speed_kph / 2 + current.speed_kph / 2
            distance_km += midpoint_speed * dt / 3600
            # A stopped interval requires both endpoint speeds below the threshold.
            if max(prev.speed_kph, current.speed_kph) <= config.stopped_kph:
                stopped_s += dt
            accel = (current.speed_kph - prev.speed_kph) / (3.6 * dt)
            if not math.isfinite(accel) or not math.isfinite(distance_km):
                raise TelemetryError("Numeric range is too large for reliable analysis.")
            trackers["hard_braking"].step(prev.timestamp_s, current.timestamp_s,
                                         accel if accel <= -config.braking_mps2 else None)
            trackers["hard_acceleration"].step(prev.timestamp_s, current.timestamp_s,
                                              accel if accel >= config.acceleration_mps2 else None)
            # Both endpoints must meet the chosen threshold; no interpolation of crossing time.
            trackers["speed_threshold"].step(prev.timestamp_s, current.timestamp_s,
                                          max(prev.speed_kph, current.speed_kph)
                                          if min(prev.speed_kph, current.speed_kph) >= config.speed_threshold_kph
                                          else None)
        series.append({**asdict(current), "acceleration_mps2": accel, "gap_before": gap})
    for tracker in trackers.values():
        tracker.close()
    events = sorted(
        (event.to_dict() for tracker in trackers.values() for event in tracker.events),
        key=lambda e: (e["start_s"], e["kind"]),
    )
    summary = {
        "samples": len(samples),
        "elapsed_s": round(elapsed, 3),
        "observed_s": round(observed_s, 3),
        "coverage_pct": round(100 * (observed_s / elapsed), 2),
        "distance_km": round(distance_km, 4),
        "average_speed_kph": round((distance_km / observed_s) * 3600, 2) if observed_s else None,
        "max_speed_kph": max(s.speed_kph for s in samples),
        "stopped_s": round(stopped_s, 3),
        "gap_count": gap_count,
        "event_count": len(events),
        "event_counts": {kind: len(tracker.events) for kind, tracker in trackers.items()},
    }
    return {"summary": summary, "config": asdict(config), "events": events, "gaps": gaps, "series": series}
