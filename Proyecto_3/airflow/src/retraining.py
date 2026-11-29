import json
import os

import mlflow

from src.features import FEATURES

from src.datasets import dataset_hash

from src.training import train_one_model

from src.incremental import (
    build_incremental_partitions
)

from src.production import (
    evaluate_production_on_data
)

from src.registry import evaluate_promotion


def train_incremental_candidate(
    historical_partitions,
    current,
    production_reference,
    policy,
    training_decision
):

    if training_decision["decision"] != "TRAIN":

        raise RuntimeError(
            "Training has not been authorized"
        )

    if policy["source_group"] != 8:

        raise ValueError("Invalid source group")

    partitions, partition_report = (
        build_incremental_partitions(
            historical_partitions,
            current,
            policy
        )
    )

    import pandas as pd

    dataset = pd.concat(
        list(partitions.values()),
        ignore_index=True
    )

    full_hash = dataset_hash(dataset)

    mlflow.set_tracking_uri(
        os.getenv(
            "MLFLOW_TRACKING_URI",
            "http://mlflow:5000"
        )
    )

    mlflow.set_experiment(
        os.getenv(
            "MLFLOW_EXPERIMENT_NAME",
            "proyecto3-real-estate"
        )
    )

    reason = json.dumps(
        training_decision["reasons"],
        allow_nan=False
    )

    candidate = train_one_model(
        name="random_forest_b",
        features=FEATURES,
        partitions=partitions,
        policy=policy,
        full_dataset_hash=full_hash,
        training_reason=reason
    )

    with mlflow.start_run(
        run_id=candidate["run_id"]
    ):

        mlflow.set_tags({
            "phase": "incremental_training",
            "selected_candidate": "true",
            "reference_production_version":
                production_reference["version"],
            "reference_production_run_id":
                production_reference["run_id"]
        })

        mlflow.log_dict(
            partition_report,
            "datasets/incremental_partitions.json"
        )

        mlflow.log_dict(
            training_decision,
            "reports/training_decision.json"
        )

    return {
        "candidate": candidate,
        "dataset_hash": full_hash,
        "partition_report": partition_report
    }, partitions


def compare_candidate_with_production(
    candidate,
    production_reference,
    test_dataset,
    policy
):

    from src.registry import get_client

    client = get_client()

    run = client.get_run(
        candidate["run_id"]
    )

    expected_hash = run.data.tags.get(
        "test_dataset_hash"
    )

    actual_hash = dataset_hash(
        test_dataset
    )

    if actual_hash != expected_hash:

        raise RuntimeError(
            "Candidate evaluation dataset mismatch"
        )

    production = evaluate_production_on_data(
        production_reference,
        test_dataset
    )

    candidate_metrics = candidate[
        "metrics"
    ]["test"]

    production_metrics = production[
        "current_metrics"
    ]

    decision = evaluate_promotion(
        candidate_metrics,
        production_metrics,
        policy
    )

    return {
        **decision,
        "comparison_type": "CANDIDATE_VS_PRODUCTION",
        "candidate_run_id": candidate["run_id"],
        "production_run_id":
            production_reference["run_id"],
        "production_version":
            production_reference["version"],
        "evaluation_dataset_hash": actual_hash,
        "evaluation_records": len(test_dataset),
        "candidate_metrics": candidate_metrics,
        "production_metrics": production_metrics
    }
