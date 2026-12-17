import math
import unittest

from vectortrace.core import Config, Sample, TelemetryError, analyze, parse_csv, samples_to_csv
from vectortrace.synthetic import demo_trip


class CsvTests(unittest.TestCase):
    def test_optional_columns_and_bom(self):
        x = parse_csv("\ufefftimestamp_s,speed_kph\n0,10\n1,20\n")
        self.assertEqual(x, [Sample(0, 10), Sample(1, 20)])

    def test_round_trip(self):
        self.assertEqual(parse_csv(samples_to_csv(demo_trip())), demo_trip())

    def test_reject_invalid_inputs(self):
        cases = [
            "time,speed\n0,1\n1,2\n",
            "timestamp_s,speed_kph\n0,1\n",
            "timestamp_s,speed_kph\n0,1\n0,2\n",
            "timestamp_s,speed_kph\n3,1\n2,2\n",
            "timestamp_s,speed_kph\n0,-1\n1,2\n",
            "timestamp_s,speed_kph\n0,NaN\n1,2\n",
            "timestamp_s,speed_kph\n0,inf\n1,2\n",
            "timestamp_s,speed_kph\n0,nope\n1,2\n",
            "timestamp_s,speed_kph\n0,\n1,2\n",
            "timestamp_s,speed_kph,speed_kph\n0,1,2\n1,2,3\n",
            "timestamp_s,speed_kph\n0,1,extra\n1,2\n",
            "timestamp_s,speed_kph,latitude\n0,1,0\n1,2,2\n",
            "timestamp_s,speed_kph,latitude,longitude\n0,1,91,0\n1,2,2,2\n",
            "timestamp_s,speed_kph,latitude,longitude\n0,1,1,\n1,2,2,2\n",
            "timestamp_s,speed_kph,rpm\n0,1,-1\n1,2,3\n",
        ]
        for raw in cases:
            with self.subTest(raw=raw), self.assertRaises(TelemetryError):
                parse_csv(raw)


class AnalysisTests(unittest.TestCase):
    def test_constant_speed_distance(self):
        report = analyze([Sample(0, 36), Sample(1, 36), Sample(2, 36)])
        self.assertAlmostEqual(report["summary"]["distance_km"], 0.02)
        self.assertEqual(report["summary"]["average_speed_kph"], 36)
        self.assertEqual(report["summary"]["event_count"], 0)

    def test_irregular_intervals(self):
        report = analyze([Sample(50, 0), Sample(51, 36), Sample(53, 72)])
        self.assertAlmostEqual(report["summary"]["distance_km"], 0.035)
        self.assertAlmostEqual(report["series"][1]["acceleration_mps2"], 10)
        self.assertAlmostEqual(report["series"][2]["acceleration_mps2"], 5)
        self.assertEqual(report["events"][0]["duration_s"], 3)
        self.assertEqual(report["events"][0]["start_s"], 50)

    def test_braking_merge_and_peak(self):
        report = analyze([Sample(0, 72), Sample(1, 54), Sample(2, 18), Sample(3, 18)])
        self.assertEqual(len(report["events"]), 1)
        event = report["events"][0]
        self.assertEqual(event["kind"], "hard_braking")
        self.assertEqual(event["duration_s"], 2)
        self.assertAlmostEqual(event["peak"], -10)

    def test_minimum_duration_filters_noise(self):
        report = analyze([Sample(0, 10), Sample(.1, 20), Sample(.2, 20)],
                         Config(min_event_s=.5))
        self.assertEqual(report["events"], [])

    def test_gap_breaks_contiguous_events(self):
        report = analyze([Sample(0, 90), Sample(1, 90), Sample(10, 90), Sample(11, 90)])
        self.assertEqual(report["summary"]["event_counts"]["speed_threshold"], 2)
        self.assertEqual(report["summary"]["observed_s"], 2)
        self.assertAlmostEqual(report["summary"]["coverage_pct"], 18.18)
        self.assertAlmostEqual(report["summary"]["distance_km"], .05)
        self.assertIsNone(report["series"][2]["acceleration_mps2"])
        self.assertTrue(report["series"][2]["gap_before"])

    def test_all_gaps(self):
        report = analyze([Sample(0, 80), Sample(10, 100)])
        self.assertEqual(report["summary"]["distance_km"], 0)
        self.assertIsNone(report["summary"]["average_speed_kph"])
        self.assertEqual(report["summary"]["coverage_pct"], 0)

    def test_stopped_time_both_endpoints(self):
        report = analyze([Sample(0, 0), Sample(1, 0), Sample(2, 5), Sample(3, 0)])
        self.assertEqual(report["summary"]["stopped_s"], 1)

    def test_config_rejects_bad_values(self):
        for value in (0, -5, math.nan, math.inf, "1", True):
            with self.subTest(value=value), self.assertRaises(TelemetryError):
                Config(max_gap_s=value)
        with self.assertRaises(TelemetryError):
            Config(speed_threshold_kph=.5)

    def test_synthetic_expected_events(self):
        result = analyze(demo_trip())
        self.assertEqual(result["summary"]["samples"], 228)
        self.assertEqual(result["summary"]["gap_count"], 1)
        self.assertEqual(result["summary"]["observed_s"], 113)
        self.assertEqual(result["summary"]["event_counts"],
                         {"hard_braking": 2, "hard_acceleration": 1, "speed_threshold": 1})
        self.assertEqual(result["summary"]["max_speed_kph"], 90)

    def test_custom_config(self):
        report = analyze(demo_trip(), Config(speed_threshold_kph=100, braking_mps2=5, acceleration_mps2=5))
        self.assertEqual(report["events"], [])

    def test_invalid_order_in_direct_api(self):
        with self.assertRaises(TelemetryError):
            analyze([Sample(1, 20), Sample(0, 20)])


if __name__ == "__main__":
    unittest.main()
