import hashlib

import numpy as np
import pandas as pd

from src.database import get_connection
from src.features import FEATURES, TARGET


def load_clean_dataset(batch_ids=None):

    query = """
        SELECT
            property_id,
            batch_id,
            row_hash,
            bed,
            bath,
            acre_lot,
            house_size,
            state,
            city,
            zip_code,
            price
        FROM clean_data.properties
    """

    params = []

    if batch_ids is not None:

        if not batch_ids:
            raise ValueError("No batch IDs supplied")

        query += " WHERE batch_id = ANY(%s)"

        params.append(list(batch_ids))

    query += " ORDER BY row_hash"

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute(
                "SET TRANSACTION READ ONLY"
            )

            cur.execute(query, params)

            rows = cur.fetchall()

            columns = [
                item[0]
                for item in cur.description
            ]

    df = pd.DataFrame(
        rows,
        columns=columns
    )

    if df.empty:
        raise RuntimeError("CLEAN dataset is empty")

    if df["row_hash"].duplicated().any():
        raise RuntimeError(
            "Duplicate hashes in CLEAN dataset"
        )

    for column in [
        "bed",
        "bath",
        "acre_lot",
        "house_size",
        TARGET
    ]:

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )

    for column in [
        "state",
        "city",
        "zip_code"
    ]:

        df[column] = df[column].map(
            lambda value:
                str(value)
                if pd.notna(value)
                else np.nan
        )

    if not (
        np.isfinite(df[TARGET])
        & (df[TARGET] > 0)
    ).all():
        raise RuntimeError("Invalid target in CLEAN")

    return df


def dataset_hash(df):

    hashes = sorted(
        df["row_hash"].astype(str).tolist()
    )

    return hashlib.sha256(
        "\n".join(hashes).encode("utf-8")
    ).hexdigest()
