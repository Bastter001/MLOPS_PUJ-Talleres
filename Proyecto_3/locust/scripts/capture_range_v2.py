import json
import math
import sys

import requests


BASE = "http://prometheus:9090"

START = sys.argv[1]
END = sys.argv[2]


QUERIES = {

    "fastapi_cpu_millicores": '''
        1000 * sum(
            rate(container_cpu_usage_seconds_total{
                job="kubernetes-cadvisor",
                namespace="mlops",
                container="fastapi",
                cpu="total"
            }[1m])
        )
    ''',

    "fastapi_memory_mib": '''
        sum(container_memory_working_set_bytes{
            job="kubernetes-cadvisor",
            namespace="mlops",
            container="fastapi"
        }) / 1024 / 1024
    ''',

    "locust_cpu_millicores": '''
        1000 * sum(
            rate(container_cpu_usage_seconds_total{
                job="kubernetes-cadvisor",
                namespace="mlops",
                container="locust",
                cpu="total"
            }[1m])
        )
    ''',

    "locust_memory_mib": '''
        sum(container_memory_working_set_bytes{
            job="kubernetes-cadvisor",
            namespace="mlops",
            container="locust"
        }) / 1024 / 1024
    ''',

    "postgres_cpu_millicores": '''
        1000 * sum(
            rate(container_cpu_usage_seconds_total{
                job="kubernetes-cadvisor",
                namespace="mlops",
                pod="postgres-0",
                container!="",
                cpu="total"
            }[1m])
        )
    ''',

    "postgres_memory_mib": '''
        sum(container_memory_working_set_bytes{
            job="kubernetes-cadvisor",
            namespace="mlops",
            pod="postgres-0",
            container!=""
        }) / 1024 / 1024
    ''',

    "requests_per_second": '''
        sum(rate(
            inference_requests_total{
                job="fastapi"
            }[1m]
        ))
    ''',

    "latency_p95_ms": '''
        1000 * histogram_quantile(
            0.95,
            sum by (le)(
                rate(
                    inference_latency_seconds_bucket{
                        job="fastapi"
                    }[1m]
                )
            )
        )
    ''',

    "model_ready": '''
        model_ready{job="fastapi"}
    ''',

    "fastapi_up": '''
        up{job="fastapi"}
    '''

}


QUERIES.update({

    "active_inferences":
        'inference_active{job="fastapi"}',

    "overload_rate":
        'rate(inference_overload_total{job="fastapi"}[1m])',

    "audit_error_rate":
        'rate(inference_audit_errors_total{job="fastapi"}[1m])',

    "admission_wait_p95_ms":
        '1000 * histogram_quantile(0.95, sum by(le)'
        '(rate(inference_admission_wait_seconds_bucket'
        '{job="fastapi"}[1m])))',

    "http_429_rate":
        'sum(rate(inference_requests_total'
        '{job="fastapi",status="429"}[1m]))',

    "http_200_rate":
        'sum(rate(inference_requests_total'
        '{job="fastapi",status="200"}[1m]))',

    "http_5xx_rate":
        'sum(rate(inference_requests_total'
        '{job="fastapi",status=~"5.."}[1m]))'

})



QUERIES.update({
    "benchmark_up": 'up{job="fastapi"}',

    "benchmark_ready":
        'model_ready{job="fastapi"}',

    "benchmark_process_start":
        'process_start_time_seconds{job="fastapi"}'
})

report = {
    "start": START,
    "end": END,
    "step_seconds": 5,
    "metrics": {},
    "statistics": {},
    "errors": {}
}


for name, expression in QUERIES.items():

    try:

        response = requests.get(
            BASE + "/api/v1/query_range",
            params={
                "query": expression,
                "start": START,
                "end": END,
                "step": "5s"
            },
            timeout=30
        )

        response.raise_for_status()

        result = response.json()

        assert result["status"] == "success"

        series = result["data"]["result"]

        values = []

        for item in series:

            for timestamp, raw_value in item["values"]:

                value = float(raw_value)

                if math.isfinite(value):

                    values.append(value)

        report["metrics"][name] = series

        report["statistics"][name] = {

            "samples": len(values),

            "minimum":
                min(values) if values else None,

            "maximum":
                max(values) if values else None,

            "average":
                sum(values) / len(values)
                if values else None
        }

    except Exception as exc:

        report["metrics"][name] = None
        report["statistics"][name] = None
        report["errors"][name] = str(exc)


print(json.dumps(
    report,
    indent=2,
    allow_nan=False
))
