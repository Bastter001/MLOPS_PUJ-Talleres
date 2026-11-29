import json
import os

from pathlib import Path


def export_final_stats(environment):

    destination = os.getenv("LOCUST_FINAL_STATS_PATH")

    if not destination:
        return

    stats = environment.stats.total

    report = {
        "source": "locust_final_runtime_stats",
        "requests": stats.num_requests,
        "failures": stats.num_failures,
        "successful_requests": (
            stats.num_requests - stats.num_failures
        ),
        "requests_per_second": stats.total_rps,
        "average_latency_ms": stats.avg_response_time,
        "p50_ms": stats.get_response_time_percentile(0.50),
        "p95_ms": stats.get_response_time_percentile(0.95),
        "p99_ms": stats.get_response_time_percentile(0.99),
        "maximum_latency_ms": stats.max_response_time,
        "failure_details": [
            {
                "Error": str(item.error),
                "Occurrences": item.occurrences
            }
            for item in environment.stats.errors.values()
        ]
    }

    path = Path(destination)
    temporary = path.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(report, indent=2, allow_nan=False)
        + "\n"
    )

    temporary.replace(path)

    print("LOCUST_FINAL_STATS_EXPORTED:", path)
