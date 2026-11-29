import gzip
import tempfile

from pathlib import Path

import mlflow
import pandas as pd

from src.splitting import partition_hash


def log_partition_manifest(partitions):

    frames = []

    for role, subset in partitions.items():

        frame = subset[
            ["batch_id", "row_hash"]
        ].copy()

        frame["dataset_role"] = role

        frames.append(frame)

    manifest = pd.concat(
        frames,
        ignore_index=True
    )

    if manifest["row_hash"].duplicated().any():

        raise RuntimeError(
            "Duplicate hashes in partition manifest"
        )

    manifest = manifest.sort_values([
        "dataset_role",
        "row_hash"
    ])

    with tempfile.TemporaryDirectory() as directory:

        path = (
            Path(directory)
            / "partition_manifest.csv.gz"
        )

        with gzip.open(
            path,
            "wt",
            encoding="utf-8"
        ) as file:

            manifest.to_csv(
                file,
                index=False
            )

        mlflow.log_artifact(
            str(path),
            artifact_path="datasets"
        )

    return {
        "records": len(manifest),
        "roles": {
            role: {
                "records": len(subset),
                "hash": partition_hash(subset)
            }
            for role, subset in partitions.items()
        }
    }
