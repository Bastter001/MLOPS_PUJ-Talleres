import json
import sys

import requests


BASE = "http://prometheus:9090"

START = sys.argv[1]
END = sys.argv[2]


QUERIES = {

    "fastapi_available": '''
        up{job="fastapi"}
    ''',

    "model_ready": '''
        model_ready{job="fastapi"}
    ''',

    "process_start_time": '''
        process_start_time_seconds{
            job="fastapi"
        }
    ''',

    "counter_resets": '''
        sum(
            resets(
                inference_requests_total{
                    job="fastapi"
                }[2m]
            )
        )
    ''',

    "http_requests_by_status": '''
        sum by (status)(
            rate(
                inference_requests_total{
                    job="fastapi"
                }[30s]
            )
        )
    ''',

    "audit_error_rate": '''
        rate(
            inference_audit_errors_total{
                job="fastapi"
            }[30s]
        )
    ''',

    "fastapi_cpu_millicores": '''
        1000 * sum(
            rate(
                container_cpu_usage_seconds_total{
                    job="kubernetes-cadvisor",
                    namespace="mlops",
                    container="fastapi",
                    cpu="total"
                }[1m]
            )
        )
    ''',

    "fastapi_memory_mib": '''
        sum(
            container_memory_working_set_bytes{
                job="kubernetes-cadvisor",
                namespace="mlops",
                container="fastapi"
            }
        ) / 1024 / 1024
    ''',

    "process_memory_mib": '''
        process_resident_memory_bytes{
            job="fastapi"
        } / 1024 / 1024
    ''',

    "locust_cpu_millicores": '''
        1000 * sum(
            rate(
                container_cpu_usage_seconds_total{
                    job="kubernetes-cadvisor",
                    namespace="mlops",
                    container="locust",
                    cpu="total"
                }[1m]
            )
        )
    ''',

    "postgres_cpu_millicores": '''
        1000 * sum(
            rate(
                container_cpu_usage_seconds_total{
                    job="kubernetes-cadvisor",
                    namespace="mlops",
                    pod="postgres-0",
                    container!="",
                    cpu="total"
                }[1m]
            )
        )
    '''

}


report = {
    "start": START,
    "end": END,
    "metrics": {}
}

for name, expression in QUERIES.items():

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

    report["metrics"][name] = (
        result["data"]["result"]
    )

print(json.dumps(report, indent=2))
