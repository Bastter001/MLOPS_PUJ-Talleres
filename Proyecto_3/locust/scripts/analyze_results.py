import csv
import json
import sys

from pathlib import Path


directory = Path(sys.argv[1])

with (directory / "results_stats.csv").open() as file:

    rows = list(csv.DictReader(file))

row = next(
    item for item in rows
    if item["Name"] == "Aggregated"
)

requests = int(row["Request Count"])

failures = int(row["Failure Count"])

assert requests > 0, "No requests were generated"

success_rate = (
    (requests - failures) / requests
) * 100

before = json.loads(
    (directory / "prometheus-before.json")
    .read_text()
)

after = json.loads(
    (directory / "prometheus-after.json")
    .read_text()
)


def metric(report, name):

    values = report["metrics"][name]

    assert len(values) == 1, (name, values)

    return float(values[0]["value"][1])


def database_count(filename):

    with (directory / filename).open() as file:

        return sum(
            int(item["requests"])
            for item in csv.DictReader(file)
        )


report = {

    "scenario": directory.name,

    "requests": requests,

    "failures": failures,

    "success_rate_percent": success_rate,

    "requests_per_second":
        float(row["Requests/s"]),

    "average_latency_ms":
        float(row["Average Response Time"]),

    "p50_ms":
        float(row["50%"]),

    "p95_ms":
        float(row["95%"]),

    "p99_ms":
        float(row["99%"]),

    "maximum_latency_ms":
        float(row["Max Response Time"]),

    "prometheus_requests_delta":
        metric(after, "requests_total")
        - metric(before, "requests_total"),

    "database_requests_delta":
        database_count("database-after.csv")
        - database_count("database-before.csv"),

    "audit_errors_delta":
        metric(after, "audit_errors")
        - metric(before, "audit_errors"),

    "server_errors_delta":
        metric(after, "server_errors")
        - metric(before, "server_errors"),

    "fastapi_unchanged":
        json.loads(
            (directory / "fastapi-before.json")
            .read_text()
        )
        ==
        json.loads(
            (directory / "fastapi-after.json")
            .read_text()
        ),

    "locust_exit_code":
        int(
            (directory / "exit-code.txt")
            .read_text().strip()
        )
}

report["checks"] = {

    "success_rate":
        success_rate >= 99,

    "p95":
        report["p95_ms"] <= 2000,

    "p99":
        report["p99_ms"] <= 5000,

    "audit_errors":
        report["audit_errors_delta"] == 0,

    "server_errors":
        report["server_errors_delta"] == 0,

    "fastapi_unchanged":
        report["fastapi_unchanged"],

    "requests_reconciled":
        requests
        == report["prometheus_requests_delta"]
        == report["database_requests_delta"]

}

report["accepted"] = (
    all(report["checks"].values())
    and report["locust_exit_code"] == 0
)

(directory / "summary.json").write_text(
    json.dumps(report, indent=2) + "\n"
)

print(json.dumps(report, indent=2))

print(
    "LOAD_TEST_ACCEPTED:"
    if report["accepted"]
    else "LOAD_TEST_REQUIRES_REVIEW:",
    directory.name
)
