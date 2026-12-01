import csv
import json
import subprocess
import sys
import tempfile

from pathlib import Path


analyzer = Path(
    "locust/scripts/analyze_results_v3.py"
).resolve()

config = json.loads(
    Path("locust/config/champion-v4.json").read_text()
)


def test_case(
    name,
    before_version="4",
    after_version="4",
    database_version="4",
    after_run_id=None,
    final_statistics=True
):

    with tempfile.TemporaryDirectory() as tmp:

        directory = Path(tmp)

        def write_json(filename, data):

            (directory / filename).write_text(
                json.dumps(data)
            )

        def snapshot(version, run_id, total):

            def sample(value):

                return [{
                    "metric": {},
                    "value": [0, str(value)]
                }]

            return {
                "metrics": {
                    "requests_total": sample(total),
                    "successful_requests": sample(total),
                    "audit_errors": sample(0),
                    "overload_requests": sample(0),
                    "process_start_time": sample(100),
                    "fastapi_up": sample(1),
                    "model_version": [{
                        "metric": {
                            "model_name": config["model_name"],
                            "model_version": version,
                            "run_id": run_id
                        },
                        "value": [0, "1"]
                    }]
                },
                "errors": {}
            }

        run_id = config["expected_mlflow_run_id"]

        write_json("benchmark-config.json", config)

        write_json(
            "prometheus-before.json",
            snapshot(before_version, run_id, 100)
        )

        write_json(
            "prometheus-after.json",
            snapshot(
                after_version,
                after_run_id or run_id,
                110
            )
        )

        pods = [{"uid": "synthetic-test-pod"}]

        write_json("fastapi-before.json", pods)
        write_json("fastapi-after.json", pods)

        for filename, total in (
            ("database-before.csv", 100),
            ("database-after.csv", 110)
        ):

            with (directory / filename).open("w") as file:

                writer = csv.DictWriter(
                    file,
                    fieldnames=[
                        "model_version",
                        "status",
                        "requests"
                    ]
                )

                writer.writeheader()

                writer.writerow({
                    "model_version": database_version,
                    "status": "SUCCESS",
                    "requests": total
                })

        (directory / "results_failures.csv").write_text(
            "Error,Occurrences\n"
        )

        (directory / "results_stats.csv").write_text(
            "Name,Request Count,Failure Count,"
            "Requests/s,Average Response Time,"
            "50%,95%,99%,Max Response Time\n"
            "Aggregated,10,0,2,100,90,200,300,350\n"
        )

        if final_statistics:

            write_json("final-stats.json", {
                "requests": 10,
                "failures": 0,
                "requests_per_second": 2,
                "average_latency_ms": 100,
                "p50_ms": 90,
                "p95_ms": 200,
                "p99_ms": 300,
                "maximum_latency_ms": 350,
                "failure_details": []
            })

        (directory / "exit-code.txt").write_text("0\n")

        def stats(value):

            return {
                "minimum": value,
                "maximum": value,
                "samples": 3
            }

        write_json("prometheus-range.json", {
            "start": "2026-12-01T00:00:00Z",
            "end": "2026-12-01T00:00:10Z",
            "step_seconds": 5,
            "errors": {},
            "statistics": {
                "benchmark_up": stats(1),
                "benchmark_ready": stats(1),
                "benchmark_process_start": stats(100),
                "active_inferences": stats(1)
            }
        })

        subprocess.run(
            [
                sys.executable,
                str(analyzer),
                str(directory)
            ],
            check=True,
            capture_output=True,
            text=True
        )

        result = json.loads(
            (directory / "summary.json").read_text()
        )

        print(
            name,
            "ACCEPTED:", result["accepted"]
        )

        return result


valid = test_case("VALID_CHAMPION")

assert valid["accepted"]

wrong_before = test_case(
    "WRONG_MODEL_BEFORE",
    before_version="2"
)

assert not wrong_before["accepted"]

assert not wrong_before["stability_checks"][
    "expected_model_before"
]

wrong_after = test_case(
    "WRONG_MODEL_AFTER",
    after_version="3"
)

assert not wrong_after["accepted"]

wrong_database = test_case(
    "WRONG_DATABASE_VERSION",
    database_version="2"
)

assert not wrong_database["accepted"]

assert wrong_database["unexpected_version_successes"] == 10

wrong_run = test_case(
    "WRONG_RUN_ID",
    after_run_id="incorrect-run-id"
)

assert not wrong_run["accepted"]

missing_final = test_case(
    "MISSING_FINAL_STATISTICS",
    final_statistics=False
)

assert not missing_final["accepted"]

print("ANALYZER_V3_CONTROLLED_TESTS: 6/6 SUCCESS")
