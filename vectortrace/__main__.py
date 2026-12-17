"""Command line for generating, analyzing and replaying telemetry CSVs."""

import argparse
import json
from pathlib import Path
import sys

from .core import Config, TelemetryError, analyze, parse_csv, samples_to_csv
from .server import serve
from .synthetic import demo_trip


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vectortrace", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    gen = commands.add_parser("generate", help="Generate the deterministic sample trip")
    gen.add_argument("output", type=Path)
    report = commands.add_parser("analyze", help="Analyze a telemetry CSV")
    report.add_argument("input", type=Path)
    report.add_argument("-o", "--output", type=Path)
    report.add_argument("--speed-threshold", type=float, default=80)
    report.add_argument("--braking", type=float, default=3)
    report.add_argument("--acceleration", type=float, default=2.5)
    report.add_argument("--max-gap", type=float, default=3)
    report.add_argument("--min-event", type=float, default=0.5)
    web = commands.add_parser("serve", help="Launch the local dashboard")
    web.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    try:
        if args.command == "generate":
            args.output.write_text(samples_to_csv(demo_trip()), encoding="utf-8")
            print(f"Wrote synthetic trip: {args.output}")
        elif args.command == "analyze":
            config = Config(braking_mps2=args.braking, acceleration_mps2=args.acceleration,
                            speed_threshold_kph=args.speed_threshold, max_gap_s=args.max_gap,
                            min_event_s=args.min_event)
            result = analyze(parse_csv(args.input.read_text(encoding="utf-8")), config)
            payload = json.dumps(result, indent=2, allow_nan=False)
            if args.output:
                args.output.write_text(payload + "\n", encoding="utf-8")
                print(f"Wrote report: {args.output}")
            else:
                print(payload)
        else:
            if not 1 <= args.port <= 65535:
                raise ValueError("Port must be in the range 1–65535.")
            serve(args.port)
    except (OSError, TelemetryError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
