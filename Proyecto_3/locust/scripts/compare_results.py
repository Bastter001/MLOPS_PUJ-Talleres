import csv
import json

from pathlib import Path


ROOT = Path("docs/evidencias/locust")

reports = []

for directory in sorted(ROOT.iterdir()):

    if not directory.is_dir():

        continue

    summary_path = directory / "summary.json"

    if not summary_path.exists():

        continue

    summary = json.loads(
        summary_path.read_text()
    )

    users_path = directory / "users.txt"

    users = (
        int(users_path.read_text())
        if users_path.exists()
        else 1 if directory.name.startswith("smoke-")
        else None
    )

    range_path = directory / "prometheus-range.json"

    resource_stats = {}

    if range_path.exists():

        resource_stats = json.loads(
            range_path.read_text()
        ).get("statistics", {})

    def maximum(name):

        return resource_stats.get(
            name, {}
        ).get("maximum")

    reports.append({

        "scenario": directory.name,

        "users": users,

        "requests": summary["requests"],

        "failures": summary["failures"],

        "success_rate_percent":
            summary["success_rate_percent"],

        "requests_per_second":
            summary["requests_per_second"],

        "average_latency_ms":
            summary["average_latency_ms"],

        "p50_ms": summary["p50_ms"],

        "p95_ms": summary["p95_ms"],

        "p99_ms": summary["p99_ms"],

        "maximum_latency_ms":
            summary["maximum_latency_ms"],

        "fastapi_cpu_max_millicores":
            maximum("fastapi_cpu_millicores"),

        "fastapi_memory_max_mib":
            maximum("fastapi_memory_mib"),

        "locust_cpu_max_millicores":
            maximum("locust_cpu_millicores"),

        "locust_memory_max_mib":
            maximum("locust_memory_mib"),

        "postgres_cpu_max_millicores":
            maximum("postgres_cpu_millicores"),

        "database_requests_delta":
            summary["database_requests_delta"],

        "prometheus_requests_delta":
            summary["prometheus_requests_delta"],

        "audit_errors_delta":
            summary["audit_errors_delta"],

        "fastapi_unchanged":
            summary["fastapi_unchanged"],

        "accepted": summary["accepted"]

    })


assert reports, "No load test reports found"

reports.sort(
    key=lambda row: (
        row["users"] or 0,
        row["scenario"]
    )
)

output = ROOT / "comparison.csv"

with output.open("w", newline="") as file:

    writer = csv.DictWriter(
        file,
        fieldnames=list(reports[0])
    )

    writer.writeheader()

    writer.writerows(reports)

(ROOT / "comparison.json").write_text(
    json.dumps(
        reports,
        indent=2
    ) + "\n"
)

print(json.dumps(
    reports,
    indent=2
))

print("SCENARIOS_FOUND:", len(reports))

print("COMPARISON_CREATED:", output)
