# VectorTrace

**Local-first vehicle telemetry replay and explainable event analytics.**

VectorTrace turns a timestamped vehicle-speed log into an interactive trip timeline, observed-distance estimate, route preview and configurable event report. It is designed as an automotive data-engineering learning project: every event is calculated from a documented rule, and missing observations are never silently bridged.


## Quick start

Requires Python 3.10+; no third-party runtime dependencies, API keys or cloud services.

```bash
git clone https://github.com/Om-0/vectortrace.git
cd vectortrace
python -m vectortrace serve
```

Open **http://127.0.0.1:8765**. The dashboard loads a synthetic example automatically. You can play the trip, scrub through the timeline, click events, import a compatible CSV, configure detection thresholds, and export the report as JSON.

### CLI

```bash
python -m vectortrace generate demo.csv
python -m vectortrace analyze demo.csv -o report.json
python -m vectortrace analyze demo.csv --braking 3.5 --speed-threshold 95
python -m unittest discover -s tests -v
```

## Input contract

CSV requires two fields; optional fields may be left empty.

| Header | Units / meaning |
|---|---|
| `timestamp_s` | Non-negative seconds, strictly increasing; may start at any value |
| `speed_kph` | Non-negative speed in km/h |
| `rpm` | Optional engine RPM |
| `latitude`, `longitude` | Optional decimal-degree coordinate pair |

```csv
timestamp_s,speed_kph,rpm,latitude,longitude
0,0,800,0.02,0.02
1,18,1280,0.02002,0.02001
2,36,1800,0.02009,0.02004
3,36,1800,0.02018,0.02007
```

The CSV reader rejects non-finite values, duplicate/reversed timestamps, missing required headers, malformed coordinates and files over 100,000 samples. The local HTTP API also caps the request body at 10 MiB. The web UI accepts files up to 9 MiB before JSON encoding.

## Analytics and assumptions

For two adjacent samples separated by `Δt` seconds:

- **Acceleration**: `a = (v₂ − v₁) / (3.6 × Δt)`, in m/s².
- **Observed distance**: trapezoidal integration of the two speeds, `(v₁ + v₂) × Δt / 7200`, in km.
- **Observed average speed**: distance divided by observed time in hours.
- **Coverage**: observed duration divided by elapsed duration.
- **Stopped duration**: counts only intervals where both endpoint speeds are at or below the stopped-speed threshold.

Adjacent qualifying intervals merge into one event; an interruption or data gap terminates the event. Events shorter than the configured minimum duration are omitted.

| Rule | Default |
|---|---:|
| Hard braking | Acceleration ≤ −3.0 m/s² |
| Hard acceleration | Acceleration ≥ 2.5 m/s² |
| Speed threshold | Both endpoint speeds ≥ 80 km/h |
| Minimum event duration | 0.5 s |
| Maximum valid interval | 3.0 s |

The threshold is user-defined, not a posted speed limit. Intervals exceeding the maximum gap are excluded from distance, stopped duration and event detection; charts break across them. GPS is only used for a local route preview (not navigation, map matching or distance integration).

### Reproducible demo

The included fictional 2 Hz sample trip has a deliberate 7-second gap between observations. With default settings the expected output is:

| Metric | Value |
|---|---:|
| Samples | 228 |
| Elapsed duration | 120 s |
| Observed duration | 113 s |
| Coverage | 94.17% |
| Observed distance | 1.3402 km |
| Peak speed | 90 km/h |
| Hard braking events | 2 |
| Hard acceleration events | 1 |
| Speed threshold events | 1 |

These are deterministic synthetic results verified by regression tests, **not real-world detection accuracy or a trained model**.

## Architecture

```mermaid
flowchart LR
  A[CSV telemetry] --> B[Schema and unit validation]
  D[Synthetic generator] --> B
  B --> C[Interval analysis and gap detection]
  C --> E[Event segmentation]
  C --> F[Summary metrics]
  E --> G[JSON report]
  F --> G
  G --> H[Local replay dashboard]
  G --> I[CLI export]
```

- `vectortrace/core.py` — data model, parsing, event segmentation, integration.
- `vectortrace/synthetic.py` — deterministic fictional trip.
- `vectortrace/server.py` — loopback HTTP API and static dashboard.
- `vectortrace/web/` — accessible HTML controls and Canvas-based charts.
- `tests/` — standard-library unit and HTTP integration tests.
- `examples/demo_trip.csv` — reproducible input.
- `.github/workflows/ci.yml` — multi-version test matrix.

## Limitations and direction

- Speed differentiation is sensitive to sampling rate and sensor noise. This project does not estimate a driver's overall safety or diagnose a vehicle.
- Distance is speed-integrated and only reflects observed intervals; it is not a GPS odometer.
- The route preview uses an approximate local coordinate projection. Large-area trips and antimeridian crossings require a proper geospatial projection.
- There is no live OBD-II ingestion, CAN bus decoding, road context, learned model or real-vehicle validation in v1.
- Useful next steps: noisy-real-log benchmarks, configurable median filtering, OBD-II adapter import, and offline map support.

## Privacy

The server binds to loopback only and does not store uploaded logs. Data stays in the browser and local server process unless the user explicitly saves a file. Do not expose the development server to a network or treat it as an authenticated multi-user service.

## License

MIT.
