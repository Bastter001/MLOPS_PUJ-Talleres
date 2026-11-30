import socket
import json
import time

import requests
from src.database import get_connection


def reachable(host, port, timeout=3):
    try:
        with socket.create_connection(
            (host, port), timeout=timeout
        ):
            return True
    except OSError:
        return False


checks = {}

for attempt in range(60):
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT current_database(),
                           current_user
                """)
                database, user = cur.fetchone()

        response = requests.get(
            "http://validation-mlflow:5000/health",
            timeout=5
        )

        response.raise_for_status()
        break

    except Exception:
        time.sleep(5)

else:
    raise RuntimeError(
        "Validation services unavailable"
    )

checks["validation_database"] = (
    database == "proyecto3_validation"
)

checks["validation_user"] = (
    user == "proyecto3_training"
)

checks["validation_mlflow"] = (
    response.status_code == 200
)

targets = {
    "production_postgres": (
        "postgres.mlops.svc.cluster.local", 5432
    ),
    "production_mlflow": (
        "mlflow.mlops.svc.cluster.local", 5000
    ),
    "production_data_api": (
        "data-api.mlops.svc.cluster.local", 80
    ),
    "production_fastapi": (
        "inference-api.mlops.svc.cluster.local", 8000
    ),
    "production_minio": (
        "minio.mlops.svc.cluster.local", 9000
    )
}

for name, (host, port) in targets.items():

    addresses = socket.getaddrinfo(
        host, port,
        type=socket.SOCK_STREAM
    )

    checks[name + "_dns_resolved"] = bool(addresses)

    checks[name + "_blocked"] = (
        not reachable(host, port)
    )

    for address in addresses:
        ip = address[4][0]

        checks[name + "_ip_" + ip + "_blocked"] = (
            not reachable(ip, port)
        )

report = {
    "checks": checks,
    "isolation_confirmed": all(checks.values())
}

print(json.dumps(report, indent=2))

assert report["isolation_confirmed"], (
    "Network isolation failed"
)

print("VALIDATION_ISOLATION: SUCCESS")
