"""Deterministic, explicitly synthetic trip generator for repeatable demos."""

from __future__ import annotations

import math
from .core import Sample


def demo_trip() -> list[Sample]:
    """120-second trip with acceleration, braking, threshold exceedance and a dropout."""
    # t / speed breakpoints. Interpolate at 2 Hz; omit samples during known dropout.
    profile = [(0, 0), (6, 0), (12, 28), (16, 72), (30, 72), (40, 90),
               (51, 90), (55, 38), (64, 38), (70, 52), (83, 52),
               (86, 12), (90, 0), (105, 0), (112, 36), (120, 36)]
    samples: list[Sample] = []
    index = 0
    distance_m = 0.0
    previous_speed = 0.0
    for i in range(241):
        t = i / 2
        while index < len(profile) - 2 and t > profile[index + 1][0]:
            index += 1
        a, b = profile[index], profile[index + 1]
        speed = a[1] + (b[1] - a[1]) * (t - a[0]) / (b[0] - a[0])
        if i:
            distance_m += (previous_speed + speed) * 0.5 / 3.6 * 0.5
        previous_speed = speed
        if 66 < t < 73:
            continue
        # Fictional local track in a curved coordinate path, not a real driving trace.
        lat = 0.02 + distance_m / 111_000
        lon = 0.02 + (0.27 * distance_m + 35 * math.sin(distance_m / 145)) / 111_000
        rpm = 800 + speed * 27 + 70 * math.sin(t / 5)
        samples.append(Sample(t, round(speed, 4), round(rpm, 1), round(lat, 7), round(lon, 7)))
    return samples
