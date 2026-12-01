import json

from pathlib import Path

from src.database import get_connection

from src.data_quality import (
    load_raw_batch,
    validate_and_prepare
)

from src.training import train_models


RUN_ID = "grupo8_initial_ingestion_20261128T173417Z"

POLICY_PATH = Path(
    "/opt/airflow/proyecto3-config/"
    "training_policy.json"
)


with POLICY_PATH.open() as file:
    policy = json.load(file)


with get_connection() as conn:
    with conn.cursor() as cur:

        cur.execute(
            """
            SELECT batch_id
            FROM raw_data.batches
            WHERE dag_run_id = %s
              AND source_group = 8
            """,
            (RUN_ID,)
        )

        result = cur.fetchone()


if result is None:
    raise RuntimeError(
        "Initial batch not found"
    )


batch_id = result[0]

print("BATCH_ID:", batch_id)

df = load_raw_batch(batch_id)

prepared, quality_report = (
    validate_and_prepare(df, policy)
)

print("===== DATA QUALITY =====")

print(
    json.dumps(
        quality_report,
        indent=2
    )
)

if quality_report["status"] != "PASSED":
    raise RuntimeError(
        "Data quality validation failed"
    )

print("===== MODEL TRAINING =====")

report = train_models(
    prepared,
    policy,
    batch_id
)

print("INITIAL_TRAINING: SUCCESS")
