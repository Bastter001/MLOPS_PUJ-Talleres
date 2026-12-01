import json
from datetime import datetime, timezone

import requests


BASE = "http://prometheus:9090"

QUERIES = {

    "requests_total":
        'sum(inference_requests_total{job="fastapi"})',

    "successful_requests":
        'sum(inference_requests_total'
        '{job="fastapi",status="200"})',

    "validation_errors":
        'sum(inference_requests_total'
        '{job="fastapi",status="422"}) or vector(0)',

    "server_errors":
        'sum(inference_requests_total'
        '{job="fastapi",status=~"5.."}) or vector(0)',

    "audit_errors":
        'sum(inference_audit_errors_total'
        '{job="fastapi"})',

    "model_ready":
        'model_ready{job="fastapi"}',

    "model_version":
        'loaded_model_info{job="fastapi"}',

    "fastapi_cpu_millicores":
        '1000 * sum(rate('
        'container_cpu_usage_seconds_total'
        '{namespace="mlops",container="fastapi",'
        'cpu="total"}[1m]))',

    "fastapi_memory_bytes":
        'sum(container_memory_working_set_bytes'
        '{namespace="mlops",container="fastapi"})',

    "locust_cpu_millicores":
        '1000 * sum(rate('
        'container_cpu_usage_seconds_total'
        '{namespace="mlops",container="locust",'
        'cpu="total"}[1m]))',

    "locust_memory_bytes":
        'sum(container_memory_working_set_bytes'
        '{namespace="mlops",container="locust"})'

}


report = {
    "captured_at": datetime.now(
        timezone.utc
    ).isoformat(),
    "metrics": {}
}

for name, expression in QUERIES.items():

    response = requests.get(
        BASE + "/api/v1/query",
        params={"query": expression},
        timeout=20
    )

    response.raise_for_status()

    data = response.json()

    assert data["status"] == "success"

    report["metrics"][name] = (
        data["data"]["result"]
    )

print(json.dumps(report, indent=2))
