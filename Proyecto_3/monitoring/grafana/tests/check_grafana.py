import base64
import json
import sys

import requests


BASE = "http://grafana:3000"

secret = json.load(sys.stdin)["data"]

username = base64.b64decode(
    secret["admin-user"]
).decode()

password = base64.b64decode(
    secret["admin-password"]
).decode()

session = requests.Session()

session.auth = (username, password)


def get(path, params=None):

    response = session.get(
        BASE + path,
        params=params,
        timeout=30
    )

    response.raise_for_status()

    return response.json()


health = get("/api/health")

assert health["database"] == "ok"

print("GRAFANA_HEALTH: SUCCESS")

print("GRAFANA_VERSION:", health["version"])


datasource = get(
    "/api/datasources/uid/proyecto3-prometheus"
)

assert datasource["type"] == "prometheus"

assert datasource["url"] == (
    "http://prometheus.mlops.svc.cluster.local:9090"
)

print("PROMETHEUS_DATASOURCE: SUCCESS")

print("DATASOURCE_UID:", datasource["uid"])


datasource_health = get(
    "/api/datasources/uid/"
    "proyecto3-prometheus/health"
)

assert datasource_health["status"].lower() == "ok"

print("DATASOURCE_HEALTH: SUCCESS")


expected = {
    "proyecto3-fastapi": 13,
    "proyecto3-kubernetes": 7,
    "proyecto3-load-testing": 10
}

total_panels = 0

for uid, count in expected.items():

    result = get(
        "/api/dashboards/uid/" + uid
    )

    dashboard = result["dashboard"]

    metadata = result["meta"]

    assert dashboard["uid"] == uid

    assert len(dashboard["panels"]) == count

    assert metadata["provisioned"]

    total_panels += count

    print(
        "DASHBOARD_VERIFIED:",
        uid,
        "PANELS:",
        count
    )

assert total_panels == 30

print("TOTAL_PANELS:", total_panels)


result = get(
    "/api/datasources/proxy/uid/"
    "proyecto3-prometheus/api/v1/query",
    params={
        "query": 'model_ready{job="fastapi"}'
    }
)

assert result["status"] == "success"

samples = result["data"]["result"]

assert len(samples) == 1

assert float(samples[0]["value"][1]) == 1

print("PROMETHEUS_QUERY_THROUGH_GRAFANA: SUCCESS")


result = get(
    "/api/datasources/proxy/uid/"
    "proyecto3-prometheus/api/v1/query",
    params={
        "query": 'loaded_model_info{job="fastapi"}'
    }
)

assert result["status"] == "success"

samples = result["data"]["result"]

assert len(samples) == 1

assert samples[0]["metric"]["model_version"] == "2"

print("CHAMPION_VERSION:", "2")

print("GRAFANA_INTEGRATION: SUCCESS")
