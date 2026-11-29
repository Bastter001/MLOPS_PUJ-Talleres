import json
import logging
import os

from pathlib import Path

import mlflow

from src.serving_validation import validate_registered_model

from src import settings

from src.database import get_connection

from src.audit import (
    initialize_run,
    update_run,
    finish_run,
    save_validation,
    get_run_history,
    record_failure
)

from src.ingestion import (
    fetch_and_preserve_batch,
    verify_raw_batch
)

from src.validation import inspect_schema

from src.batch_analysis import inspect_batch_quality

from src.preprocessing import process_stored_batch

from src.datasets import (
    load_clean_dataset,
    dataset_hash
)

from src.production import (
    get_production_reference,
    reconstruct_production_partitions,
    evaluate_production_on_data
)

from src.drift import (
    detect_new_categories,
    detect_data_drift
)

from src.decision import decide_training

from src.retraining import (
    train_incremental_candidate,
    compare_candidate_with_production
)

from src.incremental import build_incremental_partitions

from src.registry import (
    MODEL_NAME,
    MODEL_ALIAS,
    get_client,
    get_production_version,
    register_candidate
)


logger = logging.getLogger(__name__)


def policy():

    path = Path(
        "/opt/airflow/proyecto3-config/"
        "training_policy.json"
    )

    with path.open() as file:
        result = json.load(file)

    if result["source_group"] != 8:
        raise RuntimeError("Invalid source group")

    return result


def pull(context, task_id):

    result = context["ti"].xcom_pull(
        task_ids=task_id
    )

    if result is None:
        raise RuntimeError(
            f"Missing task result: {task_id}"
        )

    return result


def get_batch_id(context):

    return pull(
        context,
        "store_raw_batch"
    )["batch_id"]


def accumulated_count():

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute("""
                SELECT COUNT(*)
                FROM clean_data.properties
            """)

            return cur.fetchone()[0]


def failure_callback(context):

    try:

        record_failure(
            context["run_id"],
            context.get("exception")
            or "Airflow task failed"
        )

    except Exception:

        logger.exception(
            "Unable to persist failure audit"
        )


def start_run(**context):

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute("""
                SELECT dag_run_id, final_status
                FROM audit.training_history
                WHERE final_status IN (
                    'REQUESTING',
                    'INGESTION_UNCERTAIN',
                    'PROMOTION_PENDING',
                    'RAW_STORED',
                    'RUNNING',
                    'FAILED'
                )
                  AND dag_run_id <> %s
            """, (context["run_id"],))

            pending = cur.fetchall()

    if pending:

        raise RuntimeError(
            f"Unresolved previous executions: {pending}"
        )

    initialize_run(
        context["run_id"],
        settings.GIT_COMMIT
    )


def fetch_batch(**context):

    return fetch_and_preserve_batch(
        context["run_id"]
    )


def store_raw(**context):

    result = pull(
        context,
        "fetch_batch_from_api"
    )

    verified = verify_raw_batch(
        result["batch_id"]
    )

    verified["duplicate"] = (
        result["status"] == "DUPLICATE"
    )

    update_run(
        context["run_id"],
        batch_id=result["batch_id"]
    )

    return verified


def validate_schema_task(**context):

    batch_id = get_batch_id(context)

    report = inspect_schema(batch_id)

    save_validation(
        context["run_id"],
        batch_id,
        "SCHEMA_INSPECTION",
        report["status"],
        report
    )

    update_run(
        context["run_id"],
        batch_id=batch_id,
        records_received=report.get("record_count"),
        schema_validation=report
    )

    if report["status"] != "COLUMNS_OK":

        raise RuntimeError(
            f"Schema validation failed: {report['status']}"
        )

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute("""
                UPDATE raw_data.batches
                SET schema_received = %s::jsonb,
                    record_count = %s
                WHERE batch_id = %s
            """, (
                json.dumps(report),
                report.get("record_count"),
                batch_id
            ))

    return report


def validate_quality_task(**context):

    report = inspect_batch_quality(
        get_batch_id(context),
        context["run_id"]
    )

    return report


def preprocess_task(**context):

    raw = pull(
        context,
        "store_raw_batch"
    )

    quality = pull(
        context,
        "validate_data_quality"
    )

    if raw["duplicate"]:

        return {
            **quality,
            "duplicate_batch": True,
            "inserted_this_run": 0,
            "accumulated_records": accumulated_count()
        }

    if quality["valid_ratio"] < policy()[
        "data_quality"
    ]["minimum_valid_ratio"]:

        with get_connection() as conn:
            with conn.cursor() as cur:

                cur.execute(
                    '''
                    UPDATE raw_data.batches
                    SET ingestion_status =
                        'QUALITY_REJECTED',
                        processed_at = NOW(),
                        record_count = %s
                    WHERE batch_id = %s
                    ''',
                    (
                        quality["records_received"],
                        raw["batch_id"]
                    )
                )

                if cur.rowcount != 1:

                    raise RuntimeError(
                        "Unable to register quality rejection"
                    )

        return {
            **quality,
            "quality_gate_failed": True,
            "inserted_this_run": 0,
            "accumulated_records": accumulated_count()
        }

    report = process_stored_batch(
        batch_id=raw["batch_id"],
        dag_run_id=context["run_id"]
    )

    return report


def load_analysis_data(context, reference):

    batch_id = get_batch_id(context)

    current = load_clean_dataset(
        [batch_id]
    )

    historical = (
        reconstruct_production_partitions(
            reference
        )
    )

    return historical, current


def detect_categories_task(**context):

    processed = pull(
        context,
        "preprocess_data"
    )

    reference = get_production_reference()

    if reference is None:

        raise RuntimeError(
            "Production reference unavailable. "
            "Initial bootstrap is required."
        )

    batch_id = get_batch_id(context)

    if (
        processed.get("duplicate_batch")
        or processed.get("quality_gate_failed")
        or processed.get(
            "clean_records_for_batch", 0
        ) == 0
    ):

        report = {
            "analysis_skipped": True,
            "new_category_ratio": 0.0,
            "affected_records": 0
        }

    else:

        historical, current = load_analysis_data(
            context,
            reference
        )

        report = detect_new_categories(
            historical["TRAIN"],
            current
        )

    save_validation(
        context["run_id"],
        batch_id,
        "NEW_CATEGORIES",
        (
            "SKIPPED"
            if report.get("analysis_skipped")
            else "COMPLETE"
        ),
        report
    )

    update_run(
        context["run_id"],
        new_categories=report,
        production_version=reference["version"]
    )

    return {
        "reference": reference,
        "report": report
    }


def detect_drift_task(**context):

    categories = pull(
        context,
        "detect_new_categories"
    )

    reference = categories["reference"]

    batch_id = get_batch_id(context)

    if categories["report"].get(
        "analysis_skipped"
    ):

        drift = {
            "analysis_skipped": True,
            "drift_detected": False
        }

        performance = None

    else:

        historical, current = load_analysis_data(
            context,
            reference
        )

        drift = detect_data_drift(
            historical["TRAIN"],
            current,
            policy()
        )

        performance = None

        minimum = policy()[
            "data_quality"
        ]["minimum_recent_records"]

        if len(current) >= minimum:

            partitions, _ = (
                build_incremental_partitions(
                    historical,
                    current,
                    policy()
                )
            )

            performance = (
                evaluate_production_on_data(
                    reference,
                    partitions["VALIDATION"]
                )
            )

    report = {
        "drift": drift,
        "performance": performance
    }

    save_validation(
        context["run_id"],
        batch_id,
        "DATA_DRIFT",
        (
            "SKIPPED"
            if drift.get("analysis_skipped")
            else "COMPLETE"
        ),
        report
    )

    update_run(
        context["run_id"],
        drift_report=report
    )

    return report


def decide_training_task(**context):

    processed = pull(
        context,
        "preprocess_data"
    )

    categories = pull(
        context,
        "detect_new_categories"
    )

    analysis = pull(
        context,
        "detect_data_drift"
    )

    reference = categories["reference"]

    new_records = processed.get(
        "clean_records_for_batch", 0
    )

    if (
        processed.get("duplicate_batch")
        or processed.get("quality_gate_failed")
    ):
        new_records = 0

    result = decide_training(
        policy=policy(),
        quality_report=processed,
        accumulated_records=accumulated_count(),
        production_exists=True,
        production_training_records=reference[
            "accumulated_clean_records_at_training"
        ],
        new_records=new_records,
        drift_report=analysis["drift"],
        category_report=categories["report"],
        performance_report=analysis["performance"]
    )

    if processed.get("duplicate_batch"):

        result["decision"] = "SKIP_TRAINING"

        result["reasons"] = [{
            "code": "DUPLICATE_BATCH"
        }]

    save_validation(
        context["run_id"],
        get_batch_id(context),
        "TRAINING_DECISION",
        result["decision"],
        result
    )

    update_run(
        context["run_id"],
        accumulated_records=result[
            "accumulated_records"
        ],
        training_decision=result["decision"],
        training_reason=json.dumps(
            result["reasons"],
            allow_nan=False
        ),
        production_version=reference["version"]
    )

    logger.info(
        "TRAINING_DECISION: %s",
        result
    )

    if result["decision"] == "TRAIN":

        return "train_candidate_model"

    return "skip_training"


def skip_training_task(**context):

    finish_run(
        context["run_id"],
        "SKIPPED_TRAINING"
    )

    logger.info("SKIP_TRAINING: SUCCESS")


def get_training_decision(context):

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute("""
                SELECT details
                FROM audit.validation_reports
                WHERE dag_run_id = %s
                  AND validation_type =
                      'TRAINING_DECISION'
            """, (context["run_id"],))

            row = cur.fetchone()

    if row is None:

        raise RuntimeError(
            "Training decision not found"
        )

    return row[0]


def train_candidate_task(**context):

    decision = get_training_decision(
        context
    )

    if decision["decision"] != "TRAIN":

        raise RuntimeError(
            "Training not authorized"
        )

    reference = pull(
        context,
        "detect_new_categories"
    )["reference"]

    historical, current = load_analysis_data(
        context,
        reference
    )

    result, partitions = (
        train_incremental_candidate(
            historical_partitions=historical,
            current=current,
            production_reference=reference,
            policy=policy(),
            training_decision=decision
        )
    )

    candidate = result["candidate"]

    with mlflow.start_run(
        run_id=candidate["run_id"]
    ):

        mlflow.log_param(
            "accumulated_clean_records_at_training",
            decision["accumulated_records"]
        )

        mlflow.set_tags({
            "airflow_run_id": context["run_id"],
            "source_batch_id": get_batch_id(context)
        })

    update_run(
        context["run_id"],
        mlflow_run_id=candidate["run_id"],
        candidate_metrics=candidate["metrics"]
    )

    logger.info(
        "CANDIDATE_TRAINED: %s",
        candidate["run_id"]
    )

    return result


def reconstruct_candidate_test(context):

    reference = pull(
        context,
        "detect_new_categories"
    )["reference"]

    historical, current = load_analysis_data(
        context,
        reference
    )

    partitions, report = (
        build_incremental_partitions(
            historical,
            current,
            policy()
        )
    )

    return partitions["TEST"]


def evaluate_candidate_task(**context):

    import math
    import mlflow.sklearn

    from src.features import TARGET
    from src.training import calculate_metrics

    result = pull(
        context,
        "train_candidate_model"
    )

    candidate = result["candidate"]

    client = get_client()

    run = client.get_run(
        candidate["run_id"]
    )

    if run.info.status != "FINISHED":
        raise RuntimeError("Candidate run incomplete")

    test = reconstruct_candidate_test(
        context
    )

    test_hash = dataset_hash(test)

    if test_hash != run.data.tags[
        "test_dataset_hash"
    ]:

        raise RuntimeError(
            "Candidate TEST hash mismatch"
        )

    model = mlflow.sklearn.load_model(
        candidate["model_uri"]
    )

    predictions = model.predict(
        test[candidate["features"]]
    )

    metrics = calculate_metrics(
        test[TARGET],
        predictions
    )

    for key in ("mae", "rmse"):

        expected = candidate[
            "metrics"
        ]["test"][key]

        if not math.isclose(
            metrics[key],
            expected,
            rel_tol=1e-8,
            abs_tol=1e-6
        ):

            raise RuntimeError(
                f"Reproduced metric mismatch: {key}"
            )

    report = {
        "candidate_run_id": candidate["run_id"],
        "test_dataset_hash": test_hash,
        "evaluation_records": len(test),
        "metrics": metrics
    }

    save_validation(
        context["run_id"],
        get_batch_id(context),
        "CANDIDATE_EVALUATION",
        "PASS",
        report
    )

    return report


def register_candidate_task(**context):

    result = pull(
        context,
        "train_candidate_model"
    )

    candidate = result["candidate"]

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute(
                "SELECT pg_advisory_xact_lock(83009)"
            )

            registered = register_candidate(
                model_uri=candidate["model_uri"],
                run_id=candidate["run_id"],
                dataset_hash=result["dataset_hash"]
            )

    update_run(
        context["run_id"],
        candidate_version=registered[
            "model_version"
        ]
    )

    logger.info(
        "CANDIDATE_REGISTERED: %s",
        registered
    )

    return registered


def compare_production_task(**context):

    result = pull(
        context,
        "train_candidate_model"
    )

    candidate = result["candidate"]

    reference = pull(
        context,
        "detect_new_categories"
    )["reference"]

    evaluated = pull(
        context,
        "evaluate_candidate_model"
    )

    test = reconstruct_candidate_test(
        context
    )

    comparison = (
        compare_candidate_with_production(
            candidate=candidate,
            production_reference=reference,
            test_dataset=test,
            policy=policy()
        )
    )

    if comparison["evaluation_dataset_hash"] != (
        evaluated["test_dataset_hash"]
    ):

        raise RuntimeError(
            "Comparison dataset mismatch"
        )

    save_validation(
        context["run_id"],
        get_batch_id(context),
        "PRODUCTION_COMPARISON",
        comparison["decision"],
        comparison
    )

    update_run(
        context["run_id"],
        candidate_metrics=comparison[
            "candidate_metrics"
        ],
        production_metrics=comparison[
            "production_metrics"
        ],
        performance_change=comparison
    )

    with mlflow.start_run(
        run_id=candidate["run_id"]
    ):

        mlflow.log_dict(
            comparison,
            "reports/production_comparison.json"
        )

        mlflow.log_metrics({
            "production_mae":
                comparison["production_metrics"]["mae"],
            "production_rmse":
                comparison["production_metrics"]["rmse"],
            "production_mae_improvement":
                comparison["mae_improvement"],
            "production_rmse_degradation":
                comparison["rmse_degradation"]
        })

    logger.info(
        "PRODUCTION_COMPARISON: %s",
        comparison
    )

    return comparison


def decide_promotion_task(**context):

    comparison = pull(
        context,
        "compare_with_production"
    )

    if comparison["approved"]:

        return "promote_model"

    return "reject_model"


def promote_model_task(**context):

    registered = pull(
        context,
        "register_candidate_in_mlflow"
    )

    comparison = pull(
        context,
        "compare_with_production"
    )

    candidate_version = registered[
        "model_version"
    ]

    previous_version = comparison[
        "production_version"
    ]

    if not comparison["approved"]:

        raise RuntimeError(
            "Promotion not authorized"
        )

    client = get_client()

    run_id = context["run_id"]

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute(
                "SELECT pg_advisory_xact_lock(83009)"
            )

            candidate = client.get_model_version(
                MODEL_NAME,
                candidate_version
            )

            if candidate.status != "READY":

                raise RuntimeError(
                    "Candidate is not READY"
                )

            if candidate.run_id != registered["run_id"]:

                raise RuntimeError(
                    "Candidate run mismatch"
                )

            current = get_production_version(
                client
            )

            if current is None:

                raise RuntimeError(
                    "Production version unavailable"
                )

            active_version = str(
                current.version
            )

            if active_version == candidate_version:

                history = get_run_history(run_id)

                if history["final_status"] not in (
                    "PROMOTION_PENDING",
                    "PROMOTED"
                ):

                    raise RuntimeError(
                        "Unexpected pre-existing promotion"
                    )

                logger.info(
                    "Reconciling previous promotion"
                )

            elif active_version == previous_version:

                if current.run_id != comparison[
                    "production_run_id"
                ]:

                    raise RuntimeError(
                        "Production run changed"
                    )

                serving_report = validate_registered_model(
                    MODEL_NAME,
                    candidate_version
                )

                save_validation(
                    run_id,
                    get_batch_id(context),
                    "SERVING_COMPATIBILITY",
                    "PASS",
                    serving_report
                )

                logger.info(
                    "REGISTERED_MODEL_VALIDATION: %s",
                    serving_report
                )

                update_run(
                    run_id,
                    final_status="PROMOTION_PENDING",
                    promotion_decision="PROMOTE",
                    candidate_version=candidate_version,
                    promotion_reason=json.dumps(
                        comparison,
                        allow_nan=False
                    )
                )

                client.set_registered_model_alias(
                    MODEL_NAME,
                    MODEL_ALIAS,
                    candidate_version
                )

            else:

                raise RuntimeError(
                    "Production version changed. "
                    "Promotion blocked."
                )

            confirmed = (
                client.get_model_version_by_alias(
                    MODEL_NAME,
                    MODEL_ALIAS
                )
            )

            if str(confirmed.version) != candidate_version:

                raise RuntimeError(
                    "Alias verification failed"
                )

            client.set_model_version_tag(
                MODEL_NAME,
                candidate_version,
                "promotion_decision",
                "PROMOTE"
            )

            update_run(
                run_id,
                production_version=candidate_version,
                error_message=None
            )

            finish_run(
                run_id,
                "PROMOTED"
            )

    logger.info(
        "MODEL_PROMOTED: %s",
        candidate_version
    )

    return {
        "decision": "PROMOTE",
        "previous_version": previous_version,
        "production_version": candidate_version
    }


def reject_model_task(**context):

    registered = pull(
        context,
        "register_candidate_in_mlflow"
    )

    comparison = pull(
        context,
        "compare_with_production"
    )

    if comparison["approved"]:

        raise RuntimeError(
            "Approved candidate cannot be rejected"
        )

    client = get_client()

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute(
                "SELECT pg_advisory_xact_lock(83009)"
            )

            current = get_production_version(
                client
            )

            if (
                current is None
                or str(current.version) != comparison[
                    "production_version"
                ]
            ):

                raise RuntimeError(
                    "Production changed during comparison"
                )

            if str(current.version) == registered[
                "model_version"
            ]:

                raise RuntimeError(
                    "Candidate already active"
                )

            client.set_model_version_tag(
                MODEL_NAME,
                registered["model_version"],
                "promotion_decision",
                "REJECT"
            )

            update_run(
                context["run_id"],
                candidate_version=registered[
                    "model_version"
                ],
                production_version=str(
                    current.version
                ),
                promotion_decision="REJECT",
                promotion_reason=json.dumps(
                    comparison,
                    allow_nan=False
                )
            )

            finish_run(
                context["run_id"],
                "REJECTED"
            )

    logger.info(
        "MODEL_REJECTED: %s",
        registered["model_version"]
    )

    return {
        "decision": "REJECT",
        "candidate_version": registered[
            "model_version"
        ],
        "production_version": str(
            current.version
        )
    }


def notify_result_task(**context):

    history = get_run_history(
        context["run_id"]
    )

    if history is None:

        raise RuntimeError(
            "Execution history not found"
        )

    allowed = {
        "SKIPPED_TRAINING",
        "PROMOTED",
        "REJECTED"
    }

    status = history["final_status"]

    if status not in allowed:

        raise RuntimeError(
            f"Unexpected terminal status: {status}"
        )

    result = {
        "dag_run_id": context["run_id"],
        "batch_id": history["batch_id"],
        "training_decision": history[
            "training_decision"
        ],
        "candidate_version": history[
            "candidate_version"
        ],
        "production_version": history[
            "production_version"
        ],
        "promotion_decision": history[
            "promotion_decision"
        ],
        "final_status": status
    }

    logger.info(
        "PIPELINE_RESULT: %s",
        json.dumps(result)
    )

    return result
