import csv
import json
import subprocess
import sys
import tempfile
import unittest

from pathlib import Path


SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "analyze_results_v2.py"
)


class AnalyzerTests(unittest.TestCase):

    def setUp(self):

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.directory = Path(self.temp.name)

    def write_json(self, name, data):

        (self.directory / name).write_text(
            json.dumps(data)
        )

    def write_csv(self, name, fields, rows):

        with (self.directory / name).open(
            "w", newline=""
        ) as file:

            writer = csv.DictWriter(
                file, fieldnames=fields
            )

            writer.writeheader()
            writer.writerows(rows)

    def prepare(
        self,
        requests=100,
        overload=0,
        restart=False,
        missing_metrics=False
    ):

        successful = requests - overload

        stats = {
            "Name": "Aggregated",
            "Request Count": requests,
            "Failure Count": overload,
            "Requests/s": 10,
            "Average Response Time": 150,
            "50%": 100,
            "95%": 200,
            "99%": 300,
            "Max Response Time": 400
        }

        self.write_csv(
            "results_stats.csv",
            list(stats),
            [stats]
        )

        failures = []

        if overload:
            failures.append({
                "Error": "HTTP 429",
                "Occurrences": overload
            })

        self.write_csv(
            "results_failures.csv",
            ["Error", "Occurrences"],
            failures
        )

        def metric(value):
            return [{"value": [0, str(value)]}]

        before = {
            "metrics": {
                "requests_total": metric(10),
                "successful_requests": metric(10),
                "audit_errors": metric(0),
                "overload_requests": metric(0),
                "process_start_time": metric(100),
                "fastapi_up": metric(1)
            }
        }

        after = {
            "metrics": {
                "requests_total": metric(10 + requests),
                "successful_requests": metric(10 + successful),
                "audit_errors": metric(0),
                "overload_requests": metric(overload),
                "process_start_time": metric(
                    200 if restart else 100
                ),
                "fastapi_up": metric(1)
            }
        }

        if missing_metrics:
            after["metrics"]["requests_total"] = []

        self.write_json(
            "prometheus-before.json", before
        )

        self.write_json(
            "prometheus-after.json", after
        )

        pod = [{
            "uid": "pod-1",
            "container_id": "container-1",
            "restart_count": 0
        }]

        self.write_json("fastapi-before.json", pod)

        if restart:
            pod[0]["restart_count"] = 1

        self.write_json("fastapi-after.json", pod)

        fields = ["model_version", "status", "requests"]

        self.write_csv(
            "database-before.csv",
            fields,
            [{
                "model_version": "2",
                "status": "SUCCESS",
                "requests": 10
            }]
        )

        self.write_csv(
            "database-after.csv",
            fields,
            [
                {
                    "model_version": "2",
                    "status": "SUCCESS",
                    "requests": 10 + successful
                },
                {
                    "model_version": "2",
                    "status": "OVERLOADED",
                    "requests": overload
                }
            ]
        )


        def stats(low, high):

            return {
                "samples": 7,
                "minimum": low,
                "maximum": high,
                "average": (low + high) / 2
            }

        self.write_json(
            "prometheus-range.json",
            {
                "start": "2026-11-29T15:00:00Z",
                "end": "2026-11-29T15:00:30Z",
                "step_seconds": 5,
                "errors": {},
                "statistics": {

                    "benchmark_up": stats(1, 1),

                    "benchmark_ready": stats(1, 1),

                    "benchmark_process_start": stats(
                        100,
                        200 if restart else 100
                    ),

                    "active_inferences": stats(0, 4)
                }
            }
        )

        (self.directory / "exit-code.txt").write_text(
            "1" if overload else "0"
        )

    def analyze(self):

        subprocess.run(
            [sys.executable, str(SCRIPT), str(self.directory)],
            check=True,
            capture_output=True,
            text=True
        )

        return json.loads(
            (self.directory / "summary.json").read_text()
        )

    def test_accepted_scenario(self):

        self.prepare()

        result = self.analyze()

        self.assertTrue(result["accepted"])

    def test_controlled_overload(self):

        self.prepare(overload=20)

        result = self.analyze()

        self.assertFalse(result["performance_accepted"])
        self.assertTrue(result["stability_accepted"])
        self.assertFalse(result["accepted"])

    def test_process_restart(self):

        self.prepare(restart=True)

        result = self.analyze()

        self.assertIsNone(
            result["prometheus_requests_delta"]
        )

        self.assertFalse(result["stability_accepted"])

    def test_missing_prometheus_metric(self):

        self.prepare(missing_metrics=True)

        result = self.analyze()

        self.assertIsNone(
            result["prometheus_requests_delta"]
        )

        self.assertFalse(result["accepted"])

    def test_missing_failure_report(self):

        self.prepare()

        (self.directory / "results_failures.csv").unlink()

        result = self.analyze()

        self.assertIsNone(
            result["failure_categories"]
        )

        self.assertFalse(result["accepted"])



    def test_missing_range(self):

        self.prepare()

        (self.directory / "prometheus-range.json").unlink()

        result = self.analyze()

        self.assertFalse(result["stability_accepted"])

    def test_concurrency_limit_exceeded(self):

        self.prepare()

        path = self.directory / "prometheus-range.json"

        data = json.loads(path.read_text())

        data["statistics"]["active_inferences"]["maximum"] = 5

        path.write_text(json.dumps(data))

        result = self.analyze()

        self.assertFalse(result["stability_accepted"])

    def test_incomplete_range_coverage(self):

        self.prepare()

        path = self.directory / "prometheus-range.json"

        data = json.loads(path.read_text())

        data["statistics"]["benchmark_up"]["samples"] = 6

        path.write_text(json.dumps(data))

        result = self.analyze()

        self.assertFalse(result["stability_accepted"])

    def test_capture_error(self):

        self.prepare()

        (self.directory / "capture-errors.log").write_text(
            "Missing evidence"
        )

        result = self.analyze()

        self.assertFalse(result["stability_accepted"])



    def test_final_stats_preferred_over_csv(self):

        self.prepare(requests=100)

        path = self.directory / "results_stats.csv"

        rows = list(csv.DictReader(
            path.read_text().splitlines()
        ))

        rows[0]["Request Count"] = "97"

        self.write_csv(
            "results_stats.csv",
            list(rows[0]),
            rows
        )

        self.write_json(
            "final-stats.json",
            {
                "source": "locust_final_runtime_stats",
                "requests": 100,
                "failures": 0,
                "successful_requests": 100,
                "requests_per_second": 10,
                "average_latency_ms": 150,
                "p50_ms": 100,
                "p95_ms": 200,
                "p99_ms": 300,
                "maximum_latency_ms": 400,
                "failure_details": []
            }
        )

        result = self.analyze()

        self.assertEqual(result["requests"], 100)
        self.assertEqual(result["csv_requests"], 97)

        self.assertEqual(
            result["statistics_source"],
            "locust_final_runtime_stats"
        )

        self.assertTrue(result["accepted"])

    def test_final_stats_incomplete(self):

        self.prepare()

        self.write_json(
            "final-stats.json",
            {"requests": 100}
        )

        result = self.analyze()

        self.assertFalse(result["accepted"])


if __name__ == "__main__":
    unittest.main()
