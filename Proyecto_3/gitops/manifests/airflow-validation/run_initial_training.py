import os
import json

from pathlib import Path

import mlflow

from mlflow.tracking import MlflowClient

from src.database import get_connection
from src.training import train_initial_models
from src.datasets import load_clean_dataset, dataset_hash


BATCH_ID = (
    "g8-1b2085416295b2ea09906ced28f95b16bf"
    "1add6e9e3cdfe27ceaa895dd8658a9"
)

RUN_ID = "grupo8_initial_ingestion_20261128T173417Z"

EXPECTED_RECORDS = 73784

EXPERIMENT_NAME = "proyecto3-real-estate"

MODEL_NAME = "proyecto3-real-estate-price"

POLICY_PATH = Path(
    "/opt/airflow/proyecto3-config/"
    "training_policy.json"
)


assert os.environ["GIT_COMMIT"] == (
    os.environ["EXPECTED_GIT_SHA"]
)

with POLICY_PATH.open() as file:
    policy = json.load(file)

assert policy["source_group"] == 8

print("IMAGE_METADATA: OK", flush=True)
print("POLICY_VERSION:", policy["policy_version"], flush=True)

with get_connection() as conn:
    with conn.cursor() as cur:

        cur.execute("SET TRANSACTION READ ONLY")

        cur.execute("""
            SELECT
                source_group,
                record_count,
                ingestion_status
            FROM raw_data.batches
            WHERE batch_id = %s
        """, (BATCH_ID,))

        raw = cur.fetchone()

        assert raw is not None
        assert raw[0] == 8
        assert raw[1] == EXPECTED_RECORDS
        assert raw[2] == "CLEANED"

        cur.execute("""
            SELECT
                COUNT(*),
                COUNT(DISTINCT row_hash)
            FROM clean_data.properties
            WHERE batch_id = %s
        """, (BATCH_ID,))

        clean_records, unique_records = cur.fetchone()

        assert clean_records == EXPECTED_RECORDS
        assert unique_records == EXPECTED_RECORDS

        cur.execute("""
            SELECT validation_status, details
            FROM audit.validation_reports
            WHERE dag_run_id = %s
              AND batch_id = %s
              AND validation_type = 'DATA_QUALITY'
        """, (RUN_ID, BATCH_ID))

        quality = cur.fetchone()

        assert quality is not None
        assert quality[0] == "PASS"
        assert quality[1]["training_quality_gate"] is True

        assert quality[1]["valid_ratio"] >= policy[
            "data_quality"
        ]["minimum_valid_ratio"]

assert clean_records >= policy[
    "initial_training"
]["minimum_accumulated_records"]

print("CLEAN_RECORDS:", clean_records, flush=True)
print("QUALITY_GATE: PASS", flush=True)

mlflow.set_tracking_uri(
    os.environ.get(
        "MLFLOW_TRACKING_URI",
        "http://mlflow:5000"
    )
)

client = MlflowClient()

for model in client.search_registered_models():

    if (
        model.name == MODEL_NAME
        and "champion" in model.aliases
    ):
        raise RuntimeError(
            "Production model already exists"
        )

print("INITIAL_MODEL_REQUIRED: TRUE", flush=True)

df = load_clean_dataset([BATCH_ID])
current_hash = dataset_hash(df)

del df

experiment = client.get_experiment_by_name(
    EXPERIMENT_NAME
)

if experiment is not None:

    previous_runs = client.search_runs(
        experiment_ids=[experiment.experiment_id],
        filter_string=(
            f"tags.dataset_hash = '{current_hash}' "
            "AND tags.phase = 'initial_model_comparison'"
        ),
        max_results=100
    )

    if previous_runs:
        raise RuntimeError(
            "Previous training runs found for this dataset. "
            "Review MLflow before retrying."
        )

print("TRAINING_DATASET_HASH:", current_hash, flush=True)

print("===== TRAINING START =====", flush=True)

report = train_initial_models(
    policy=policy,
    batch_ids=[BATCH_ID]
)

assert report["records"] == EXPECTED_RECORDS
assert report["dataset_hash"] == current_hash
assert report["promotion_executed"] is False

print("===== INITIAL TRAINING REPORT =====", flush=True)

print(json.dumps(
    report,
    indent=2,
    allow_nan=False,
    default=str
), flush=True)

print("INITIAL_TRAINING: SUCCESS", flush=True)
