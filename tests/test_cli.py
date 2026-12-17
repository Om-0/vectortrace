import json
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO

from vectortrace.__main__ import main


class CliTests(unittest.TestCase):
    def test_generate_analyze_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            csv_path = Path(tmp) / "trip.csv"
            report_path = Path(tmp) / "report.json"
            self.assertEqual(main(["generate", str(csv_path)]), 0)
            self.assertEqual(main(["analyze", str(csv_path), "-o", str(report_path)]), 0)
            self.assertEqual(json.loads(report_path.read_text())["summary"]["event_count"], 4)

    def test_invalid_csv_returns_nonzero(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stderr(StringIO()):
            path = Path(tmp) / "bad.csv"
            path.write_text("bad,header\n1,2\n")
            self.assertEqual(main(["analyze", str(path)]), 1)
