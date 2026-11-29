import pandas as pd

from src.splitting import (
    split_dataset,
    describe_partitions
)


def build_incremental_partitions(
    historical_partitions,
    current,
    policy
):

    if current.empty:
        raise ValueError("No new records")

    historical_hashes = set()

    for subset in historical_partitions.values():

        historical_hashes.update(
            subset["row_hash"].tolist()
        )

    novel = current.loc[
        ~current["row_hash"].isin(
            historical_hashes
        )
    ].copy()

    if novel.empty:
        raise RuntimeError(
            "No novel records available"
        )

    minimum = policy[
        "data_quality"
    ]["minimum_recent_records"]

    if len(novel) < minimum:
        raise RuntimeError(
            "Insufficient novel records"
        )

    recent = split_dataset(
        novel,
        policy
    )

    train = pd.concat([
        historical_partitions["TRAIN"],
        recent["TRAIN"]
    ], ignore_index=True)

    partitions = {
        "TRAIN": train,
        "VALIDATION": recent["VALIDATION"],
        "TEST": recent["TEST"]
    }

    hashes = {
        role: set(df["row_hash"])
        for role, df in partitions.items()
    }

    if hashes["TRAIN"] & hashes["VALIDATION"]:
        raise RuntimeError("TRAIN/VALIDATION overlap")

    if hashes["TRAIN"] & hashes["TEST"]:
        raise RuntimeError("TRAIN/TEST overlap")

    if hashes["VALIDATION"] & hashes["TEST"]:
        raise RuntimeError("VALIDATION/TEST overlap")

    if hashes["TEST"] & historical_hashes:
        raise RuntimeError(
            "Historical records found in recent TEST"
        )

    for role, subset in partitions.items():

        if subset["row_hash"].duplicated().any():

            raise RuntimeError(
                f"Duplicated rows in {role}"
            )

    report = {
        "historical_train_records": len(
            historical_partitions["TRAIN"]
        ),
        "historical_records": len(historical_hashes),
        "received_current_records": len(current),
        "novel_records": len(novel),
        "excluded_historical_duplicates":
            len(current) - len(novel),
        "recent_partitions":
            describe_partitions(recent),
        "candidate_partitions":
            describe_partitions(partitions)
    }

    return partitions, report
