import csv
from datetime import datetime
import json
import math
import re
import sys

from pathlib import Path


directory = Path(sys.argv[1])
issues = []

config = json.loads(
    (directory / "benchmark-config.json").read_text()
)

expected_version = str(
    config["expected_model_version"]
)

expected_run_id = config["expected_mlflow_run_id"]

expected_model_name = config["model_name"]

acceptance = config["acceptance"]

assert config["source_group"] == 8

assert expected_version.isdigit()

assert 0 < acceptance["minimum_success_rate"] <= 1

assert acceptance["maximum_p95_ms"] > 0

assert acceptance["maximum_p99_ms"] >= (
    acceptance["maximum_p95_ms"]
)


def read_json(filename):

    try:
        return json.loads(
            (directory / filename).read_text()
        )
    except Exception as exc:
        issues.append(f"{filename}: {exc}")
        return None


def read_csv(filename):

    try:
        with (directory / filename).open() as file:
            return list(csv.DictReader(file))
    except Exception as exc:
        issues.append(f"{filename}: {exc}")
        return None


def metric(report, name):

    if not isinstance(report, dict):
        return None

    values = report.get("metrics", {}).get(name)

    if not values or len(values) != 1:
        return None

    try:
        value = float(values[0]["value"][1])

        return value if math.isfinite(value) else None

    except (KeyError, TypeError, ValueError, IndexError):
        return None


def delta(before, after, name, same_process):

    if not same_process:
        return None

    a = metric(before, name)
    b = metric(after, name)

    if a is None or b is None or b < a:
        return None

    return b - a


def database_counts(filename):

    rows = read_csv(filename)

    if rows is None:
        return None

    try:
        return {
            (row["model_version"], row["status"]):
                int(row["requests"])
            for row in rows
        }
    except (KeyError, ValueError) as exc:
        issues.append(str(exc))
        return None


def database_delta(before, after, status=None):

    if before is None or after is None:
        return None

    keys = set(before) | set(after)

    if status is not None:
        keys = {key for key in keys if key[1] == status}

    differences = [
        after.get(key, 0) - before.get(key, 0)
        for key in keys
    ]

    if any(value < 0 for value in differences):
        return None

    return sum(differences)


def classify_failures(rows):

    if rows is None:
        return None

    counts = {
        "overload": 0,
        "server_errors": 0,
        "transport_errors": 0,
        "invalid_response": 0,
        "other_errors": 0
    }

    for row in rows:

        try:
            error = row["Error"]
            count = int(row["Occurrences"])

            if not isinstance(error, str) or count < 0:
                raise ValueError("Invalid failure record")

        except (KeyError, TypeError, ValueError) as exc:
            issues.append(f"Invalid failure CSV: {exc}")
            return None

        if "HTTP 429" in error:
            key = "overload"

        elif re.search(r"HTTP 5[0-9]{2}", error):
            key = "server_errors"

        elif "TRANSPORT_" in error or re.search(
            r"HTTP 0\b", error
        ):
            key = "transport_errors"

        elif "INVALID_RESPONSE" in error:
            key = "invalid_response"

        else:
            key = "other_errors"

        counts[key] += count

    return counts


rows = read_csv("results_stats.csv") or []

row = next(
    (item for item in rows if item["Name"] == "Aggregated"),
    {}
)


def number(name, cast=float):

    try:
        value = cast(row[name])
        return value if math.isfinite(value) else None
    except (KeyError, ValueError, TypeError):
        return None



final_stats_path = directory / "final-stats.json"

final_stats = (
    read_json("final-stats.json")
    if final_stats_path.exists()
    else None
)

statistics_source = "locust_csv"

csv_requests = number("Request Count", int)

if isinstance(final_stats, dict):

    mapping = {
        "Request Count": "requests",
        "Failure Count": "failures",
        "Requests/s": "requests_per_second",
        "Average Response Time": "average_latency_ms",
        "50%": "p50_ms",
        "95%": "p95_ms",
        "99%": "p99_ms",
        "Max Response Time": "maximum_latency_ms"
    }

    if all(key in final_stats for key in mapping.values()):

        row = {
            key: final_stats[value]
            for key, value in mapping.items()
        }

        statistics_source = "locust_final_runtime_stats"

    else:
        issues.append("Incomplete final statistics")


requests = number("Request Count", int)
failures = number("Failure Count", int)

successful = None
success_rate = None

if (
    requests is not None
    and failures is not None
    and 0 <= failures <= requests
):

    successful = requests - failures

    if requests > 0:
        success_rate = 100 * successful / requests


before = read_json("prometheus-before.json")
after = read_json("prometheus-after.json")

pods_before = read_json("fastapi-before.json")
pods_after = read_json("fastapi-after.json")

same_pod = (
    isinstance(pods_before, list)
    and len(pods_before) == 1
    and pods_before == pods_after
)

start_before = metric(before, "process_start_time")
start_after = metric(after, "process_start_time")

same_process = (
    same_pod
    and start_before is not None
    and start_before == start_after
)

db_before = database_counts("database-before.csv")
db_after = database_counts("database-after.csv")

csv_failure_rows = read_csv("results_failures.csv")

if statistics_source == "locust_final_runtime_stats":
    categories = classify_failures(
        final_stats.get("failure_details")
    )
else:
    categories = classify_failures(csv_failure_rows)

try:
    exit_code = int(
        (directory / "exit-code.txt").read_text().strip()
    )
except Exception:
    exit_code = None


report = {
    "scenario": directory.name,
    "statistics_source": statistics_source,
    "csv_requests": csv_requests,

    "requests": requests,
    "failures": failures,
    "successful_requests": successful,
    "success_rate_percent": success_rate,

    "requests_per_second": number("Requests/s"),
    "average_latency_ms": number("Average Response Time"),
    "p50_ms": number("50%"),
    "p95_ms": number("95%"),
    "p99_ms": number("99%"),
    "maximum_latency_ms": number("Max Response Time"),

    "failure_categories": categories,

    "prometheus_requests_delta": delta(
        before, after, "requests_total", same_process
    ),

    "prometheus_success_delta": delta(
        before, after, "successful_requests", same_process
    ),

    "audit_errors_delta": delta(
        before, after, "audit_errors", same_process
    ),

    "overload_delta": delta(
        before, after, "overload_requests", same_process
    ),

    "database_requests_delta": database_delta(
        db_before, db_after
    ),

    "database_success_delta": database_delta(
        db_before, db_after, "SUCCESS"
    ),

    "database_overload_delta": database_delta(
        db_before, db_after, "OVERLOADED"
    ),

    "fastapi_unchanged": same_pod,
    "process_unchanged": same_process,
    "locust_exit_code": exit_code,

    "issues": issues
}


def matches(expected, *values):

    return (
        expected is not None
        and all(
            value is not None and value == expected
            for value in values
        )
    )


report["performance_checks"] = {

    "success_rate": (
        success_rate is not None
        and success_rate >= (
            100 * acceptance["minimum_success_rate"]
        )
    ),

    "p95": (
        report["p95_ms"] is not None
        and report["p95_ms"] <= (
            acceptance["maximum_p95_ms"]
        )
    ),

    "p99": (
        report["p99_ms"] is not None
        and report["p99_ms"] <= (
            acceptance["maximum_p99_ms"]
        )
    )
}


report["stability_checks"] = {

    "requests_generated": (
        requests is not None and requests > 0
    ),

    "process_unchanged": same_process,

    "audit_errors": (
        report["audit_errors_delta"] == 0
    ),

    "scrape_up_at_boundaries": (
        metric(before, "fastapi_up") == 1
        and metric(after, "fastapi_up") == 1
    ),

    "no_uncontrolled_failures": (
        categories is not None
        and all(
            categories[name] == 0
            for name in (
                "server_errors",
                "transport_errors",
                "invalid_response",
                "other_errors"
            )
        )
    ),

    "failures_classified": (
        categories is not None
        and sum(categories.values()) == failures
    ),

    "requests_reconciled": matches(
        requests,
        report["prometheus_requests_delta"],
        report["database_requests_delta"]
    ),

    "successful_requests_reconciled": matches(
        successful,
        report["prometheus_success_delta"],
        report["database_success_delta"]
    ),

    "overload_reconciled": matches(
        categories["overload"] if categories else None,
        report["overload_delta"],
        report["database_overload_delta"]
    ),

    "locust_exit_consistent": (
        exit_code == 0 if failures == 0
        else exit_code == 1
    ),

    "evidence_readable": not issues
}



range_report = read_json("prometheus-range.json")

range_stats = (
    range_report.get("statistics", {})
    if isinstance(range_report, dict)
    else {}
)


def range_check(name, minimum=None, maximum=None):

    item = range_stats.get(name)

    if not isinstance(item, dict):
        return False

    try:
        low = float(item["minimum"])
        high = float(item["maximum"])
        samples = int(item["samples"])

    except (KeyError, TypeError, ValueError):
        return False

    if not (
        math.isfinite(low)
        and math.isfinite(high)
        and samples > 0
    ):
        return False

    if minimum is not None and low < minimum:
        return False

    if maximum is not None and high > maximum:
        return False

    return True


process_range = (
    range_stats.get("benchmark_process_start")
    or {}
)


def expected_samples():

    try:
        start = datetime.fromisoformat(
            range_report["start"].replace("Z", "+00:00")
        )

        end = datetime.fromisoformat(
            range_report["end"].replace("Z", "+00:00")
        )

        step = int(range_report["step_seconds"])

        duration = (end - start).total_seconds()

        if step <= 0 or duration <= 0:
            return None

        return int(duration // step) + 1

    except (KeyError, TypeError, ValueError, AttributeError):
        return None


expected = expected_samples()

coverage = {}

for name in (
    "benchmark_up",
    "benchmark_ready",
    "benchmark_process_start",
    "active_inferences"
):

    item = range_stats.get(name) or {}

    coverage[name] = (
        item.get("samples", 0) / expected
        if expected
        else None
    )

report["range_coverage"] = coverage

report["stability_checks"]["range_coverage_complete"] = (
    all(value == 1.0 for value in coverage.values())
)

report["range_statistics"] = range_stats

report["stability_checks"].update({

    "scrape_up_during_test":
        range_check("benchmark_up", 1, 1),

    "model_ready_during_test":
        range_check("benchmark_ready", 1, 1),

    "process_stable_during_test": (
        range_check(
            "benchmark_process_start",
            start_before,
            start_before
        )
        and start_before is not None
        and process_range.get("minimum")
        == process_range.get("maximum")
    ),

    "concurrency_within_limit":
        range_check("active_inferences", 0, 4),

    "range_capture_without_errors": (
        isinstance(range_report, dict)
        and range_report.get("errors") == {}
    ),

    "capture_without_errors": (
        not (directory / "capture-errors.log").exists()
    )
})

report["stability_checks"]["evidence_readable"] = (
    not issues
)

def expected_model_loaded(snapshot):

    if not isinstance(snapshot, dict):
        return False

    series = (
        snapshot.get("metrics", {})
        .get("model_version")
    )

    if not isinstance(series, list):
        return False

    active = []

    for item in series:

        try:

            value = float(item["value"][1])

            if not math.isfinite(value):
                return False

            if value == 1.0:
                active.append(item["metric"])

        except (KeyError, ValueError, TypeError, IndexError):
            return False

    if len(active) != 1:
        return False

    model = active[0]

    return (
        model.get("model_name") == expected_model_name
        and str(model.get("model_version")) == expected_version
        and model.get("run_id") == expected_run_id
    )


def database_version_deltas():

    if db_before is None or db_after is None:
        return None

    result = []

    for key in sorted(set(db_before) | set(db_after)):

        count = (
            db_after.get(key, 0)
            - db_before.get(key, 0)
        )

        if count < 0:
            return None

        if count:

            result.append({
                "model_version": key[0],
                "status": key[1],
                "requests": count
            })

    return result


version_deltas = database_version_deltas()

expected_successes = None

unexpected_successes = None

if version_deltas is not None:

    expected_successes = sum(
        item["requests"]
        for item in version_deltas
        if item["status"] == "SUCCESS"
        and item["model_version"] == expected_version
    )

    unexpected_successes = sum(
        item["requests"]
        for item in version_deltas
        if item["status"] == "SUCCESS"
        and item["model_version"] != expected_version
    )


report["expected_model_version"] = expected_version

report["expected_mlflow_run_id"] = expected_run_id

report["acceptance_thresholds"] = acceptance

report["database_version_deltas"] = version_deltas

report["expected_version_successes"] = expected_successes

report["unexpected_version_successes"] = unexpected_successes


report["stability_checks"].update({

    "expected_model_before":
        expected_model_loaded(before),

    "expected_model_after":
        expected_model_loaded(after),

    "expected_version_reconciled":
        matches(successful, expected_successes),

    "no_unexpected_model_successes":
        unexpected_successes == 0,

    "final_runtime_statistics":
        statistics_source == "locust_final_runtime_stats"
})


report["performance_accepted"] = all(
    report["performance_checks"].values()
)

report["stability_accepted"] = all(
    report["stability_checks"].values()
)

report["accepted"] = (
    report["performance_accepted"]
    and report["stability_accepted"]
)

output = json.dumps(
    report,
    indent=2,
    allow_nan=False
)

(directory / "summary.json").write_text(
    output + "\n"
)

print(output)

print(
    "LOAD_TEST_ACCEPTED:"
    if report["accepted"]
    else "LOAD_TEST_REQUIRES_REVIEW:",
    directory.name
)
