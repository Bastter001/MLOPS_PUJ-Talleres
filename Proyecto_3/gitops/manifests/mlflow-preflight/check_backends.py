import os
import json

import boto3
import psycopg2

from importlib.metadata import version
from botocore.config import Config


checks = {}

checks["non_root"] = os.getuid() == 10001

checks["mlflow_version"] = (
    version("mlflow") == "3.5.1"
)

checks["git_commit"] = (
    os.environ.get("GIT_COMMIT")
    == "acafd2c92f8c91746d2eb0428099f5e74c41bf70"
)

with psycopg2.connect(
    host="postgres",
    port=5432,
    dbname="mlflowdb",
    user="mlops",
    connect_timeout=10,
    options="-c default_transaction_read_only=on"
) as conn:

    with conn.cursor() as cur:

        cur.execute("""
            SELECT current_database(),
                   current_user,
                   current_setting('transaction_read_only')
        """)

        database, user, read_only = cur.fetchone()

        checks["postgres_connection"] = (
            database == "mlflowdb"
            and user == "mlops"
        )

        checks["postgres_read_only"] = (
            read_only == "on"
        )

        cur.execute("""
            SELECT COUNT(*)
            FROM model_versions
            WHERE name = %s
        """, ("proyecto3-real-estate-price",))

        versions = cur.fetchone()[0]

        checks["four_model_versions"] = (
            versions == 4
        )

        cur.execute("""
            SELECT version
            FROM registered_model_aliases
            WHERE name = %s
              AND alias = 'champion'
        """, ("proyecto3-real-estate-price",))

        champion = cur.fetchone()[0]

        checks["champion_version_4"] = (
            str(champion) == "4"
        )

        cur.execute("""
            SELECT run_id
            FROM model_versions
            WHERE name = %s
              AND version = 4
        """, ("proyecto3-real-estate-price",))

        run_id = cur.fetchone()[0]

        checks["champion_run_id"] = (
            run_id
            == "dd2c997827df46e8b8b2e2fea9012727"
        )

        cur.execute("""
            SELECT version_num
            FROM alembic_version
        """)

        schema_revision = cur.fetchone()[0]


client = boto3.client(
    "s3",
    endpoint_url=os.environ["MLFLOW_S3_ENDPOINT_URL"],
    config=Config(
        connect_timeout=5,
        read_timeout=15,
        retries={"max_attempts": 1}
    )
)

bucket = "mlflow-artifacts"

client.head_bucket(Bucket=bucket)

checks["minio_connection"] = True

objects = []

for page in client.get_paginator(
    "list_objects_v2"
).paginate(Bucket=bucket):

    objects.extend(page.get("Contents", []))

total_bytes = sum(item["Size"] for item in objects)

checks["minio_objects_preserved"] = (
    len(objects) == 140
)

checks["minio_bytes_preserved"] = (
    total_bytes == 231695279
)

assert objects

response = client.get_object(
    Bucket=bucket,
    Key=objects[0]["Key"]
)

try:
    sample = response["Body"].read(1024)
finally:
    response["Body"].close()

checks["minio_object_read"] = (
    len(sample) > 0
    or objects[0]["Size"] == 0
)

report = {
    "checks": checks,
    "checks_passed": sum(checks.values()),
    "database": database,
    "schema_revision": schema_revision,
    "registered_versions": versions,
    "champion_version": str(champion),
    "champion_run_id": run_id,
    "minio_objects": len(objects),
    "minio_bytes": total_bytes,
    "preflight_confirmed": all(checks.values())
}

print(json.dumps(report, indent=2))

assert report["preflight_confirmed"], checks

print("MLFLOW_PRODUCTION_PREFLIGHT: SUCCESS")
