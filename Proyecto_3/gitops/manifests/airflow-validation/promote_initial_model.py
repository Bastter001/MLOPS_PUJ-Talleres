import os
import json

from pathlib import Path

import mlflow
import mlflow.sklearn
import numpy as np
import pandas as pd

from src.database import get_connection

from src.registry import (
    MODEL_NAME,
    MODEL_ALIAS,
    get_client,
    get_production_version,
    register_candidate,
    compare_initial_candidate
)

CANDIDATE_RUN = "b6c6ebb084ad45568ef24b4909b62a96"

BASELINE_RUN = "38a0b6cf773b4cd78a6c251968116094"

MODEL_ID = "m-a437cbaa0a6e4bdbaaebb1255d1aed44"

MODEL_URI = f"models:/{MODEL_ID}"

DATASET_HASH = (
    "892849a0600b072d3da95e8a8263d339"
    "bfc1715d438d45ab68576ea41b306977"
)

BATCH_ID = (
    "g8-1b2085416295b2ea09906ced28f95b16bf"
    "1add6e9e3cdfe27ceaa895dd8658a9"
)

AUDIT_RUN_ID = "grupo8_initial_promotion_v1"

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

assert MODEL_NAME == "proyecto3-real-estate-price"

assert MODEL_ALIAS == "champion"

client = get_client()

run = client.get_run(CANDIDATE_RUN)

logged_model = client.get_logged_model(MODEL_ID)

assert run.info.status == "FINISHED"

assert logged_model.source_run_id == CANDIDATE_RUN

assert run.data.tags.get("source_group") == "8"

assert run.data.tags.get("dataset_hash") == DATASET_HASH

assert run.data.tags.get("selected_candidate") == "true"

assert run.data.tags.get("eligible_for_promotion") == "true"

print("LOGGED_MODEL_INSPECTION: SUCCESS", flush=True)

print(
    "ARTIFACT_LOCATION:",
    logged_model.artifact_location,
    flush=True
)


def validate_serialized_model(model_uri):

    model = mlflow.sklearn.load_model(
        model_uri
    )

    samples = pd.DataFrame([
        {
            "bed": 3.0,
            "bath": 2.0,
            "acre_lot": 0.23,
            "house_size": 1837.0,
            "state": "Texas",
            "city": "Houston",
            "zip_code": "77001"
        },
        {
            "bed": 4.0,
            "bath": 3.0,
            "acre_lot": 0.5,
            "house_size": 2500.0,
            "state": "Florida",
            "city": "Miami",
            "zip_code": "33101"
        },
        {
            "bed": 3.0,
            "bath": 2.0,
            "acre_lot": 0.25,
            "house_size": 2000.0,
            "state": "UnknownState",
            "city": "UnknownCity",
            "zip_code": "99999"
        }
    ])

    predictions = model.predict(samples)

    assert len(predictions) == len(samples)

    assert np.isfinite(predictions).all()

    assert (predictions > 0).all()

    return [
        float(value)
        for value in predictions
    ]


predictions = validate_serialized_model(
    MODEL_URI
)

print(
    "PREDICTIONS:",
    json.dumps(predictions),
    flush=True
)

print(
    "UNKNOWN_CATEGORIES: OK",
    flush=True
)

print(
    "MODEL_SERIALIZATION_VALIDATION: SUCCESS",
    flush=True
)

comparison = compare_initial_candidate(
    candidate_run_id=CANDIDATE_RUN,
    baseline_run_id=BASELINE_RUN,
    policy=policy,
    dataset_role="test"
)

print("===== PROMOTION COMPARISON =====")

print(
    json.dumps(
        comparison,
        indent=2,
        allow_nan=False
    ),
    flush=True
)

from psycopg2.extras import Json


def save_audit(
    status,
    decision=None,
    candidate_version=None,
    production_version=None,
    error=None
):

    with get_connection() as conn:

        with conn.cursor() as cur:

            cur.execute("""
                INSERT INTO audit.training_history (
                    dag_run_id,
                    batch_id,
                    records_received,
                    records_valid,
                    records_rejected,
                    accumulated_records,
                    training_decision,
                    training_reason,
                    candidate_version,
                    production_version,
                    promotion_decision,
                    promotion_reason,
                    candidate_metrics,
                    production_metrics,
                    performance_change,
                    mlflow_run_id,
                    git_commit,
                    final_status,
                    error_message,
                    finished_at
                )
                VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    CASE
                        WHEN %s = 'RUNNING'
                        THEN NULL
                        ELSE NOW()
                    END
                )
                ON CONFLICT (dag_run_id)
                DO UPDATE SET
                    candidate_version =
                        EXCLUDED.candidate_version,
                    production_version =
                        EXCLUDED.production_version,
                    promotion_decision =
                        EXCLUDED.promotion_decision,
                    promotion_reason =
                        EXCLUDED.promotion_reason,
                    performance_change =
                        EXCLUDED.performance_change,
                    final_status =
                        EXCLUDED.final_status,
                    error_message =
                        EXCLUDED.error_message,
                    finished_at =
                        EXCLUDED.finished_at
            """, (
                AUDIT_RUN_ID,
                BATCH_ID,
                73784,
                73784,
                0,
                73784,
                "TRAIN",
                "Initial training with sufficient CLEAN data",
                candidate_version,
                production_version,
                decision,
                "Initial comparison against Dummy on TEST",
                Json(comparison["candidate_metrics"]),
                None,
                Json(comparison),
                CANDIDATE_RUN,
                os.environ["GIT_COMMIT"],
                status,
                error,
                status
            ))


with get_connection() as lock_conn:

    with lock_conn.cursor() as lock_cur:

        lock_cur.execute(
            "SELECT pg_advisory_xact_lock(83009)"
        )

        registered = None

        try:

            current = get_production_version(
                client
            )

            if current is not None:

                tags = current.tags

                same_candidate = (
                    tags.get("logged_model_id")
                    == MODEL_ID
                    and tags.get("dataset_hash")
                    == DATASET_HASH
                    and tags.get("candidate_run_id")
                    == CANDIDATE_RUN
                )

                if not same_candidate:

                    raise RuntimeError(
                        "Another production model exists. "
                        "Initial promotion blocked."
                    )

                if not comparison["approved"]:

                    raise RuntimeError(
                        "Existing candidate fails "
                        "the current policy"
                    )

                registered = str(current.version)

                validate_serialized_model(
                    f"models:/{MODEL_NAME}/{registered}"
                )

                save_audit(
                    status="PROMOTED",
                    decision="PROMOTE",
                    candidate_version=registered,
                    production_version=registered
                )

                print(
                    "PROMOTION_RECONCILED: SUCCESS"
                )

            else:

                save_audit(
                    status="RUNNING"
                )

                result = register_candidate(
                    model_uri=MODEL_URI,
                    run_id=CANDIDATE_RUN,
                    dataset_hash=DATASET_HASH
                )

                registered = result[
                    "model_version"
                ]

                print(
                    "REGISTERED_CANDIDATE:",
                    json.dumps(result),
                    flush=True
                )

                save_audit(
                    status="RUNNING",
                    candidate_version=registered
                )

                if comparison["approved"]:

                    version_uri = (
                        f"models:/{MODEL_NAME}/"
                        f"{registered}"
                    )

                    validate_serialized_model(
                        version_uri
                    )

                    if get_production_version(
                        client
                    ) is not None:

                        raise RuntimeError(
                            "Production changed during promotion"
                        )

                    client.set_registered_model_alias(
                        MODEL_NAME,
                        MODEL_ALIAS,
                        registered
                    )

                    active = client.get_model_version_by_alias(
                        MODEL_NAME,
                        MODEL_ALIAS
                    )

                    assert str(active.version) == registered

                    client.set_model_version_tag(
                        MODEL_NAME,
                        registered,
                        "promotion_decision",
                        "PROMOTE"
                    )

                    save_audit(
                        status="PROMOTED",
                        decision="PROMOTE",
                        candidate_version=registered,
                        production_version=registered
                    )

                    print(
                        "MODEL_PROMOTED:",
                        registered,
                        flush=True
                    )

                else:

                    client.set_model_version_tag(
                        MODEL_NAME,
                        registered,
                        "promotion_decision",
                        "REJECT"
                    )

                    save_audit(
                        status="REJECTED",
                        decision="REJECT",
                        candidate_version=registered
                    )

                    print(
                        "MODEL_REJECTED:",
                        registered,
                        flush=True
                    )

        except Exception as error:

            save_audit(
                status="FAILED",
                candidate_version=registered,
                error=str(error)[:2000]
            )

            raise


print("INITIAL_PROMOTION_WORKFLOW: SUCCESS")
