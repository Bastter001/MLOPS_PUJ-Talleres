import json
from datetime import datetime, timezone

import requests


BASE = "http://prometheus:9090"

QUERIES = {
    "requests_total":
        'sum(inference_requests_total{job="fastapi"})',

    "requests_by_status":
        'sum by(status)(inference_requests_total{job="fastapi"})',

    "successful_requests":
        'sum(inference_requests_total{job="fastapi",status="200"})',

    "audit_errors":
        'sum(inference_audit_errors_total{job="fastapi"})',

    "overload_requests":
        'sum(inference_overload_total{job="fastapi"})',

    "active_inferences":
        'inference_active{job="fastapi"}',

    "admission_count":
        'inference_admission_wait_seconds_count{job="fastapi"}',

    "process_start_time":
        'process_start_time_seconds{job="fastapi"}',

    "model_ready":
        'model_ready{job="fastapi"}',

    "model_version":
        'loaded_model_info{job="fastapi"}',

    "fastapi_up":
        'up{job="fastapi"}',

    "fastapi_cpu_millicores":
        '1000 * sum(rate(container_cpu_usage_seconds_total'
        '{namespace="mlops",container="fastapi",cpu="total"}[1m]))',

    "fastapi_memory_bytes":
        'sum(container_memory_working_set_bytes'
        '{namespace="mlops",container="fastapi"})',

    "locust_cpu_millicores":
        '1000 * sum(rate(container_cpu_usage_seconds_total'
        '{namespace="mlops",container="locust",cpu="total"}[1m]))',

    "locust_memory_bytes":
        'sum(container_memory_working_set_bytes'
        '{namespace="mlops",container="locust"})'
}

report = {
    "captured_at": datetime.now(timezone.utc).isoformat(),
    "software_version": "2.0.0",
    "metrics": {},
    "errors": {}
}

for name, expression in QUERIES.items():

    try:

        response = requests.get(
            BASE + "/api/v1/query",
            params={"query": expression},
            timeout=20
        )

        response.raise_for_status()

        data = response.json()

        if data["status"] != "success":
            raise RuntimeError(data)

        report["metrics"][name] = data["data"]["result"]

    except Exception as exc:

        report["metrics"][name] = None
        report["errors"][name] = str(exc)

print(json.dumps(report, indent=2))
