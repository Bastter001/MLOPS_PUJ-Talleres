import hashlib
import json
import os

from pathlib import Path
from types import SimpleNamespace

import mlflow
import mlflow.sklearn
import numpy as np

from sklearn.dummy import DummyRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error
from sklearn.metrics import mean_squared_error

from src import pipeline_tasks as tasks
from src.database import get_connection
from src.audit import (
    initialize_run,
    update_run,
    get_run_history
)
from src.registry import (
    get_client,
    get_production_version,
    evaluate_promotion,
    register_candidate
)


EXPECTED_POLICY_HASH = (
    "acb7b5a23c134158bf10550eb49364365"
    "b9bafcad59c20ab7c1088dcbde07c0a"
)

EXPECTED_GIT_SHA = (
    "270215480d050e07f442e88b46b527807af4a170"
)

MODEL_NAME = "proyecto3-validation-price"

EXPERIMENT_NAME = "controlled-branch-validation"

RESULTS = {}


def check_environment():

    expected = {
        "DATA_API_GROUP": "8",
        "DATA_API_URL": "http://127.0.0.1:1",
        "PROYECTO3_DB_HOST": "validation-postgres",
        "PROYECTO3_DB_NAME": "proyecto3_validation",
        "PROYECTO3_DB_USER": "proyecto3_training",
        "MLFLOW_TRACKING_URI":
            "http://validation-mlflow:5000",
        "REGISTERED_MODEL_NAME": MODEL_NAME,
        "GIT_COMMIT": EXPECTED_GIT_SHA
    }

    for key, value in expected.items():
        assert os.environ.get(key) == value, key

    path = Path(
        "/opt/airflow/proyecto3-config/"
        "training_policy.json"
    )

    actual_hash = hashlib.sha256(
        path.read_bytes()
    ).hexdigest()

    assert actual_hash == EXPECTED_POLICY_HASH

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT current_database(), current_user"
            )

            database, user = cur.fetchone()

            assert database == "proyecto3_validation"
            assert user == "proyecto3_training"

    RESULTS["environment"] = {
        "database": database,
        "user": user,
        "policy_sha256": actual_hash,
        "git_commit": EXPECTED_GIT_SHA,
        "source_group": 8,
        "data_origin": "CONTROLLED_SYNTHETIC"
    }

    print("ENVIRONMENT_SAFETY_CHECK: SUCCESS")


def seed_batch(run_id, batch_id, records):

    payload = json.dumps({
        "group_number": 8,
        "source": "CONTROLLED_SYNTHETIC",
        "data": records
    }, sort_keys=True).encode("utf-8")

    digest = hashlib.sha256(payload).hexdigest()

    initialize_run(run_id, EXPECTED_GIT_SHA)

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute("""
                INSERT INTO raw_data.batches (
                    batch_id,
                    dag_run_id,
                    source_group,
                    raw_payload,
                    content_type,
                    payload_sha256,
                    record_count,
                    ingestion_status
                )
                VALUES (
                    %s, %s, 8, %s,
                    'application/json',
                    %s, %s, 'CLEANED'
                )
            """, (
                batch_id,
                run_id,
                payload,
                digest,
                len(records)
            ))

            for item in records:

                row_hash = hashlib.sha256(
                    json.dumps(
                        item,
                        sort_keys=True
                    ).encode("utf-8")
                ).hexdigest()

                cur.execute("""
                    INSERT INTO clean_data.properties (
                        batch_id,
                        row_hash,
                        price,
                        bed,
                        bath,
                        acre_lot,
                        house_size,
                        city,
                        state,
                        zip_code
                    )
                    VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s
                    )
                """, (
                    batch_id,
                    row_hash,
                    item["price"],
                    item["bed"],
                    item["bath"],
                    item["acre_lot"],
                    item["house_size"],
                    item["city"],
                    item["state"],
                    item["zip_code"]
                ))

    update_run(
        run_id,
        batch_id=batch_id,
        records_received=len(records),
        records_valid=len(records),
        records_rejected=0,
        accumulated_records=tasks.accumulated_count()
    )


def synthetic_records(start, count):

    return [
        {
            "bed": 3,
            "bath": 2,
            "acre_lot": 0.25,
            "house_size": 1000 + index,
            "price": 150000 + index * 100,
            "city": "Validation City",
            "state": "Validation State",
            "zip_code": "00001"
        }
        for index in range(start, start + count)
    ]


class ControlledTaskInstance:

    def __init__(self, results):
        self.results = results

    def xcom_pull(self, task_ids):
        return self.results[task_ids]


def validate_skip(champion_version):

    seed_batch(
        "controlled-history",
        "controlled-history-batch",
        synthetic_records(0, 2000)
    )

    update_run(
        "controlled-history",
        final_status="SKIPPED_TRAINING"
    )

    run_id = "controlled-skip-integration"
    batch_id = "controlled-skip-batch"

    seed_batch(
        run_id,
        batch_id,
        synthetic_records(2000, 200)
    )

    inputs = {
        "store_raw_batch": {
            "batch_id": batch_id
        },
        "preprocess_data": {
            "valid_ratio": 1.0,
            "clean_records_for_batch": 200,
            "duplicate_batch": False
        },
        "detect_new_categories": {
            "reference": {
                "version": champion_version,
                "accumulated_clean_records_at_training":
                    2000
            },
            "report": {
                "new_category_ratio": 0.0
            }
        },
        "detect_data_drift": {
            "drift": {
                "drift_detected": False,
                "significant_drift_columns": []
            },
            "performance": {
                "mae_degradation": 0.02
            }
        }
    }

    context = {
        "run_id": run_id,
        "ti": ControlledTaskInstance(inputs)
    }

    branch = tasks.decide_training_task(**context)

    assert branch == "skip_training"

    tasks.skip_training_task(**context)

    result = tasks.notify_result_task(**context)

    history = get_run_history(run_id)

    assert history["final_status"] == "SKIPPED_TRAINING"

    assert history["training_decision"] == "SKIP_TRAINING"

    assert history["candidate_version"] is None

    assert history["production_version"] == champion_version

    reasons = json.loads(history["training_reason"])

    assert reasons[0]["code"] == "NO_RETRAINING_TRIGGER"

    RESULTS["skip_training"] = {
        "branch": branch,
        "result": result,
        "reasons": reasons,
        "accumulated_records": 2200,
        "new_records": 200
    }

    print("SKIP_TRAINING_INTEGRATION: SUCCESS")


def train_test_models():

    mlflow.set_tracking_uri(
        "http://validation-mlflow:5000"
    )

    mlflow.set_experiment(EXPERIMENT_NAME)

    rng = np.random.default_rng(42)

    x_train = rng.uniform(1000, 3000, (300, 1))
    x_test = rng.uniform(1000, 3000, (100, 1))

    y_train = (
        50000 + 100 * x_train[:, 0]
        + rng.normal(0, 1000, 300)
    )

    y_test = (
        50000 + 100 * x_test[:, 0]
        + rng.normal(0, 1000, 100)
    )

    train_hash = hashlib.sha256(
        np.column_stack((x_train, y_train))
        .astype("<f8").tobytes()
    ).hexdigest()

    test_hash = hashlib.sha256(
        np.column_stack((x_test, y_test))
        .astype("<f8").tobytes()
    ).hexdigest()

    results = {}

    models = {
        "champion": LinearRegression(),
        "candidate": DummyRegressor(strategy="mean")
    }

    for role, model in models.items():

        model.fit(x_train, y_train)

        prediction = model.predict(x_test)

        metrics = {
            "mae": float(
                mean_absolute_error(y_test, prediction)
            ),
            "rmse": float(
                np.sqrt(
                    mean_squared_error(y_test, prediction)
                )
            )
        }

        with mlflow.start_run(
            run_name="controlled-" + role
        ) as run:

            mlflow.set_tags({
                "source_group": "8",
                "data_origin": "CONTROLLED_SYNTHETIC",
                "dataset_hash": train_hash,
                "test_dataset_hash": test_hash,
                "policy_version": "1.0",
                "git_commit": EXPECTED_GIT_SHA
            })

            mlflow.log_metrics(metrics)

            mlflow.log_params({
                "algorithm": type(model).__name__,
                "train_records": 300,
                "test_records": 100
            })

            info = mlflow.sklearn.log_model(
                sk_model=model,
                name=role
            )

            run_id = run.info.run_id

        registered = register_candidate(
            model_uri=info.model_uri,
            run_id=run_id,
            dataset_hash=train_hash
        )

        results[role] = {
            "registered": registered,
            "metrics": metrics,
            "test_dataset_hash": test_hash
        }

        if role == "champion":

            client = get_client()

            client.set_registered_model_alias(
                MODEL_NAME,
                "champion",
                registered["model_version"]
            )

    RESULTS["trained_models"] = results

    print("CONTROLLED_MODELS_REGISTERED: SUCCESS")

    return results


def validate_rejection(models):

    champion = models["champion"]
    candidate = models["candidate"]

    champion_version = champion[
        "registered"
    ]["model_version"]

    candidate_version = candidate[
        "registered"
    ]["model_version"]

    assert champion_version != candidate_version

    assert (
        champion["test_dataset_hash"]
        == candidate["test_dataset_hash"]
    )

    comparison = evaluate_promotion(
        candidate["metrics"],
        champion["metrics"],
        tasks.policy()
    )

    comparison.update({
        "production_version": champion_version,
        "candidate_run_id":
            candidate["registered"]["run_id"],
        "production_run_id":
            champion["registered"]["run_id"],
        "candidate_metrics": candidate["metrics"],
        "production_metrics": champion["metrics"],
        "evaluation_dataset_hash":
            candidate["test_dataset_hash"],
        "evaluation_records": 100
    })

    assert comparison["approved"] is False

    assert comparison["decision"] == "REJECT"

    run_id = "controlled-reject-integration"
    batch_id = "controlled-reject-batch"

    seed_batch(
        run_id,
        batch_id,
        synthetic_records(2200, 200)
    )

    update_run(
        run_id,
        training_decision="TRAIN",
        candidate_version=candidate_version,
        production_version=champion_version,
        candidate_metrics=candidate["metrics"],
        production_metrics=champion["metrics"],
        performance_change=comparison,
        mlflow_run_id=candidate["registered"]["run_id"]
    )

    inputs = {
        "compare_with_production": comparison,
        "register_candidate_in_mlflow":
            candidate["registered"]
    }

    context = {
        "run_id": run_id,
        "ti": ControlledTaskInstance(inputs)
    }

    client = get_client()

    before = get_production_version(client)

    branch = tasks.decide_promotion_task(**context)

    assert branch == "reject_model"

    result = tasks.reject_model_task(**context)

    final = tasks.notify_result_task(**context)

    after = get_production_version(client)

    rejected = client.get_model_version(
        MODEL_NAME,
        candidate_version
    )

    history = get_run_history(run_id)

    assert history["final_status"] == "REJECTED"

    assert history["promotion_decision"] == "REJECT"

    assert rejected.tags["promotion_decision"] == "REJECT"

    assert str(before.version) == champion_version

    assert str(after.version) == champion_version

    assert before.run_id == after.run_id

    RESULTS["rejection"] = {
        "branch": branch,
        "comparison": comparison,
        "result": result,
        "final": final,
        "champion_before": str(before.version),
        "champion_after": str(after.version),
        "champion_run_id_unchanged": True,
        "candidate_version": candidate_version,
        "candidate_tag":
            rejected.tags["promotion_decision"],
        "champion_preserved": True
    }

    print("REJECTION_INTEGRATION: SUCCESS")


def main():

    check_environment()

    with get_connection() as conn:
        with conn.cursor() as cur:
            for table in (
                "raw_data.batches",
                "clean_data.properties",
                "audit.training_history"
            ):
                cur.execute(
                    "SELECT COUNT(*) FROM " + table
                )
                assert cur.fetchone()[0] == 0, (
                    "Validation database is not empty: "
                    + table
                )

    client = get_client()

    assert not client.search_model_versions(
        filter_string=f"name = '{MODEL_NAME}'"
    ), "Validation model versions already exist"

    print("EMPTY_VALIDATION_ENVIRONMENT: SUCCESS")

    models = train_test_models()

    champion_version = models[
        "champion"
    ]["registered"]["model_version"]

    client = get_client()

    before_skip = get_production_version(client)

    validate_skip(champion_version)

    after_skip = get_production_version(client)

    assert before_skip.version == after_skip.version
    assert before_skip.run_id == after_skip.run_id

    RESULTS["skip_training"]["champion_preserved"] = True

    validate_rejection(models)

    RESULTS["integration_confirmed"] = True

    print("===== INTEGRATION RESULTS =====")

    print(json.dumps(
        RESULTS,
        indent=2,
        default=str,
        allow_nan=False
    ))

    print("DECISION_BRANCH_INTEGRATION: SUCCESS")


if __name__ == "__main__":
    main()
