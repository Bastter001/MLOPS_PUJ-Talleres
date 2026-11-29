import json

import mlflow
import mlflow.sklearn

from src.database import get_connection

from src.datasets import (
    load_clean_dataset,
    dataset_hash
)

from src.splitting import (
    split_dataset,
    partition_hash
)

from src.registry import (
    MODEL_NAME,
    get_client,
    get_production_version
)

from src.training import calculate_metrics

from src.features import FEATURES, TARGET


def get_production_reference():

    client = get_client()

    version = get_production_version(client)

    if version is None:
        return None

    run = client.get_run(version.run_id)

    if run.info.status != "FINISHED":
        raise RuntimeError("Production run not finished")

    if run.data.tags.get("source_group") != "8":
        raise RuntimeError("Invalid production source group")

    if version.status != "READY":
        raise RuntimeError("Production model is not READY")

    with get_connection() as conn:

        with conn.cursor() as cur:

            cur.execute("""
                SELECT DISTINCT batch_id
                FROM audit.model_datasets
                WHERE mlflow_run_id = %s
                ORDER BY batch_id
            """, (version.run_id,))

            batch_ids = [
                row[0]
                for row in cur.fetchall()
            ]

    if not batch_ids:
        raise RuntimeError(
            "Production dataset lineage not found"
        )

    counts = {
        role: int(run.data.params[role + "_records"])
        for role in ("train", "validation", "test")
    }

    result = {
        "model_name": MODEL_NAME,
        "version": str(version.version),
        "run_id": version.run_id,
        "model_uri": (
            f"models:/{MODEL_NAME}/{version.version}"
        ),
        "batch_ids": batch_ids,
        "dataset_hash": run.data.tags["dataset_hash"],
        "dataset_records": sum(counts.values()),
        "accumulated_clean_records_at_training": int(
            run.data.params.get(
                "accumulated_clean_records_at_training",
                str(sum(counts.values()))
            )
        ),
        "partition_counts": counts,
        "train_dataset_hash":
            run.data.tags["train_dataset_hash"],
        "validation_dataset_hash":
            run.data.tags["validation_dataset_hash"],
        "test_dataset_hash":
            run.data.tags["test_dataset_hash"],
        "features": run.data.params["features"].split(","),
        "historical_test_metrics": {
            "mae": run.data.metrics["test_mae"],
            "rmse": run.data.metrics["test_rmse"],
            "r2": run.data.metrics["test_r2"]
        }
    }

    return result


def reconstruct_initial_partitions(reference):

    client = get_client()

    import tempfile

    with tempfile.TemporaryDirectory() as directory:

        policy_path = client.download_artifacts(
            reference["run_id"],
            "configuration/training_policy.json",
            directory
        )

        with open(policy_path, encoding="utf-8") as file:
            policy = json.load(file)

    df = load_clean_dataset(
        reference["batch_ids"]
    )

    if dataset_hash(df) != reference["dataset_hash"]:

        raise RuntimeError(
            "Production dataset hash mismatch"
        )

    partitions = split_dataset(df, policy)

    for role, subset in partitions.items():

        expected = reference[
            role.lower() + "_dataset_hash"
        ]

        if partition_hash(subset) != expected:

            raise RuntimeError(
                f"Partition hash mismatch: {role}"
            )

        expected_count = reference[
            "partition_counts"
        ][role.lower()]

        if len(subset) != expected_count:

            raise RuntimeError(
                f"Partition count mismatch: {role}"
            )

    return partitions


def evaluate_production_on_data(
    reference,
    current
):

    if current.empty:
        raise ValueError("Empty evaluation dataset")

    model = mlflow.sklearn.load_model(
        reference["model_uri"]
    )

    predictions = model.predict(
        current[reference["features"]]
    )

    metrics = calculate_metrics(
        current[TARGET],
        predictions
    )

    historical = reference[
        "historical_test_metrics"
    ]

    if historical["mae"] <= 0:
        raise RuntimeError("Invalid historical MAE")

    degradation = (
        metrics["mae"] - historical["mae"]
    ) / historical["mae"]

    return {
        "production_version": reference["version"],
        "production_run_id": reference["run_id"],
        "records_evaluated": len(current),
        "evaluation_dataset_hash": dataset_hash(current),
        "historical_metrics": historical,
        "current_metrics": metrics,
        "mae_degradation": degradation
    }


def reconstruct_incremental_partitions(reference):

    client = get_client()

    import tempfile

    import pandas as pd

    with tempfile.TemporaryDirectory() as directory:

        path = client.download_artifacts(
            reference["run_id"],
            "datasets/partition_manifest.csv.gz",
            directory
        )

        manifest = pd.read_csv(
            path,
            compression="gzip",
            dtype=str
        )

    if manifest["row_hash"].duplicated().any():

        raise RuntimeError(
            "Duplicated hashes in production manifest"
        )

    expected_roles = {
        "TRAIN", "VALIDATION", "TEST"
    }

    if set(manifest["dataset_role"]) != expected_roles:

        raise RuntimeError(
            "Invalid manifest roles"
        )

    df = load_clean_dataset(
        reference["batch_ids"]
    )

    merged = manifest.merge(
        df,
        on=["row_hash", "batch_id"],
        how="left",
        validate="one_to_one",
        indicator=True
    )

    if not merged["_merge"].eq("both").all():

        raise RuntimeError(
            "Some manifest records are missing"
        )

    merged = merged.drop(columns=["_merge"])

    if dataset_hash(merged) != reference["dataset_hash"]:

        raise RuntimeError(
            "Reconstructed dataset hash mismatch"
        )

    partitions = {}

    for role in expected_roles:

        subset = merged.loc[
            merged["dataset_role"] == role
        ].copy()

        subset = subset.drop(
            columns=["dataset_role"]
        )

        if partition_hash(subset) != reference[
            role.lower() + "_dataset_hash"
        ]:

            raise RuntimeError(
                f"Partition hash mismatch: {role}"
            )

        if len(subset) != reference[
            "partition_counts"
        ][role.lower()]:

            raise RuntimeError(
                f"Partition count mismatch: {role}"
            )

        partitions[role] = subset

    return partitions


def reconstruct_production_partitions(reference):

    client = get_client()

    run = client.get_run(
        reference["run_id"]
    )

    phase = run.data.tags.get("phase")

    if phase == "initial_model_comparison":

        return reconstruct_initial_partitions(
            reference
        )

    if phase == "incremental_training":

        return reconstruct_incremental_partitions(
            reference
        )

    raise RuntimeError(
        f"Unsupported production training phase: {phase}"
    )
