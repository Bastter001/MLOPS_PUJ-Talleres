import hashlib

from sklearn.model_selection import train_test_split


def split_dataset(df, policy):

    evaluation = policy["evaluation"]
    seed = policy["model"]["random_state"]

    train_ratio = evaluation["train_ratio"]
    validation_ratio = evaluation["validation_ratio"]
    test_ratio = evaluation["test_ratio"]

    if abs(
        train_ratio + validation_ratio + test_ratio - 1
    ) > 1e-8:
        raise ValueError("Invalid split ratios")

    if min(
        train_ratio,
        validation_ratio,
        test_ratio
    ) <= 0:
        raise ValueError("Ratios must be positive")

    if df["row_hash"].duplicated().any():
        raise ValueError("Duplicated row hashes")

    df = df.sort_values(
        "row_hash"
    ).reset_index(drop=True)

    train, temporary = train_test_split(
        df,
        test_size=validation_ratio + test_ratio,
        random_state=seed
    )

    validation, test = train_test_split(
        temporary,
        test_size=(
            test_ratio /
            (validation_ratio + test_ratio)
        ),
        random_state=seed
    )

    partitions = {
        "TRAIN": train,
        "VALIDATION": validation,
        "TEST": test
    }

    hashes = {
        name: set(part["row_hash"])
        for name, part in partitions.items()
    }

    assert not hashes["TRAIN"] & hashes["VALIDATION"]
    assert not hashes["TRAIN"] & hashes["TEST"]
    assert not hashes["VALIDATION"] & hashes["TEST"]

    assert sum(
        len(part)
        for part in partitions.values()
    ) == len(df)

    return partitions


def partition_hash(df):

    ordered = sorted(
        df["row_hash"].astype(str).tolist()
    )

    return hashlib.sha256(
        "\n".join(ordered).encode("utf-8")
    ).hexdigest()


def describe_partitions(partitions):

    return {
        name: {
            "records": len(df),
            "dataset_hash": partition_hash(df),
            "batch_ids": sorted(
                df["batch_id"].unique().tolist()
            )
        }
        for name, df in partitions.items()
    }
