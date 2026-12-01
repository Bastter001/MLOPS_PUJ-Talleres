import json
import math

import requests


BASE = "http://prometheus:9090"


def query(expression):

    response = requests.get(
        BASE + "/api/v1/query",
        params={"query": expression},
        timeout=20
    )

    response.raise_for_status()

    body = response.json()

    assert body["status"] == "success"

    return body["data"]["result"]


def scalar(expression):

    result = query(expression)

    assert len(result) == 1, (
        expression,
        result
    )

    value = float(
        result[0]["value"][1]
    )

    assert math.isfinite(value)

    return value


targets = query("up")

expected_jobs = {
    "fastapi",
    "prometheus",
    "kubernetes-cadvisor"
}

observed = {
    item["metric"]["job"]
    for item in targets
    if float(item["value"][1]) == 1
}

assert expected_jobs.issubset(observed)

print("SCRAPE_TARGETS_UP: SUCCESS")


ready = scalar(
    'model_ready{job="fastapi"}'
)

assert ready == 1

print("MODEL_READY: SUCCESS")


models = query(
    'loaded_model_info{job="fastapi"}'
)

assert len(models) == 1

model = models[0]["metric"]

assert model["model_version"] == "2"

assert model["run_id"] == (
    "d97353de7b0345b9a3c1a5dc43344afa"
)

print("MODEL_VERSION: SUCCESS")

print("ACTIVE_MODEL:", json.dumps(model))


requests_total = scalar(
    'sum(inference_requests_total{job="fastapi"})'
)

assert requests_total >= 8

print("INFERENCE_REQUESTS:", requests_total)


successful = scalar(
    'sum(inference_requests_total'
    '{job="fastapi",status="200"})'
)

assert successful >= 4

print("SUCCESSFUL_INFERENCES:", successful)


invalid = scalar(
    'sum(inference_requests_total'
    '{job="fastapi",status="422"})'
)

assert invalid >= 4

print("VALIDATION_ERRORS:", invalid)


audit_errors = scalar(
    'inference_audit_errors_total'
    '{job="fastapi"}'
)

assert audit_errors == 0

print("AUDIT_ERRORS:", audit_errors)


reloads = scalar(
    'model_reload_total'
    '{job="fastapi",status="success"}'
)

assert reloads >= 2

print("SUCCESSFUL_MODEL_LOADS:", reloads)


histogram_count = scalar(
    'inference_latency_seconds_count'
    '{job="fastapi"}'
)

assert histogram_count >= 8

print("LATENCY_HISTOGRAM: SUCCESS")


memory = scalar("""
    sum(
        container_memory_working_set_bytes{
            job="kubernetes-cadvisor",
            namespace="mlops",
            container="fastapi"
        }
    )
""")

assert memory > 0

print(
    "FASTAPI_MEMORY_MIB:",
    round(memory / 1024 / 1024, 2)
)


cpu_samples = query("""
    container_cpu_usage_seconds_total{
        job="kubernetes-cadvisor",
        namespace="mlops",
        container="fastapi",
        cpu="total"
    }
""")

assert cpu_samples

print("FASTAPI_CPU_METRICS: SUCCESS")


scheduler_memory = scalar("""
    sum(
        container_memory_working_set_bytes{
            job="kubernetes-cadvisor",
            namespace="mlops",
            container="scheduler"
        }
    )
""")

assert scheduler_memory > 0

print(
    "SCHEDULER_MEMORY_MIB:",
    round(
        scheduler_memory / 1024 / 1024,
        2
    )
)


print("PROMETHEUS_INTEGRATION: SUCCESS")
