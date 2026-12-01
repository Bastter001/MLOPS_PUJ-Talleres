import json
import hashlib

import numpy as np
import pandas as pd

from src.database import get_connection


FEATURES = [
    "bed",
    "bath",
    "acre_lot",
    "house_size",
    "state"
]

NUMERIC_FEATURES = [
    "bed",
    "bath",
    "acre_lot",
    "house_size"
]

TARGET = "price"

EXPECTED_COLUMNS = {
    "brokered_by",
    "status",
    "price",
    "bed",
    "bath",
    "acre_lot",
    "street",
    "city",
    "state",
    "zip_code",
    "house_size",
    "prev_sold_date"
}


def load_raw_batch(batch_id):

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute(
                """
                SELECT source_group,
                       raw_payload,
                       payload_sha256,
                       ingestion_status
                FROM raw_data.batches
                WHERE batch_id = %s
                """,
                (batch_id,)
            )

            row = cur.fetchone()

    if row is None:
        raise RuntimeError("RAW batch not found")

    group, payload, expected_hash, status = row

    if group != 8 or status != "RECEIVED":
        raise RuntimeError("Invalid RAW batch")

    payload = bytes(payload)

    actual_hash = hashlib.sha256(
        payload
    ).hexdigest()

    if actual_hash != expected_hash:
        raise RuntimeError("SHA256 mismatch")

    document = json.loads(payload)

    if int(document["group_number"]) != 8:
        raise RuntimeError("Invalid source group")

    records = document["data"]

    if not records or not all(
        isinstance(row, dict)
        and set(row) == EXPECTED_COLUMNS
        for row in records
    ):
        raise RuntimeError("Invalid record schema")

    return pd.DataFrame(records)


def validate_and_prepare(df, policy):

    original_count = len(df)

    if original_count == 0:
        raise RuntimeError("Empty batch")

    df = df.copy()

    duplicate_count = int(
        df.duplicated().sum()
    )

    df = df.drop_duplicates().copy()

    for column in NUMERIC_FEATURES + [TARGET]:

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )

    df["state"] = (
        df["state"]
        .astype("string")
        .str.strip()
    )

    invalid_states = [
        "", "nan", "none",
        "null", "n/a", "na", "nat"
    ]

    valid = pd.Series(
        True,
        index=df.index
    )

    for column in NUMERIC_FEATURES + [TARGET]:

        valid &= np.isfinite(df[column])

    valid &= df["price"] > 0
    valid &= df["bed"] > 0
    valid &= df["bath"] > 0
    valid &= df["acre_lot"] >= 0
    valid &= df["house_size"] > 0

    valid &= df["state"].notna()

    valid &= ~df["state"].str.lower().isin(
        invalid_states
    )

    valid = valid.fillna(False)

    prepared = df.loc[
        valid,
        FEATURES + [TARGET]
    ].copy()

    prepared["state"] = (
        prepared["state"].astype(str)
    )

    valid_count = len(prepared)

    valid_ratio = (
        valid_count / original_count
    )

    minimum_ratio = policy[
        "data_quality"
    ]["minimum_valid_ratio"]

    minimum_records = policy[
        "initial_training"
    ]["minimum_accumulated_records"]

    passed = (
        valid_ratio >= minimum_ratio
        and valid_count >= minimum_records
    )

    report = {
        "records_received": original_count,
        "exact_duplicates": duplicate_count,
        "invalid_records": int(
            (~valid).sum()
        ),
        "records_valid": valid_count,
        "valid_ratio": valid_ratio,
        "minimum_valid_ratio": minimum_ratio,
        "minimum_training_records": minimum_records,
        "status": "PASSED" if passed else "FAILED"
    }

    return prepared, report
