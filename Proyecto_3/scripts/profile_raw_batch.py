import json
import hashlib

import numpy as np
import pandas as pd

from src.database import get_connection

RUN_ID = "grupo8_initial_ingestion_20261128T173417Z"

with get_connection() as conn:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                batch_id,
                source_group,
                raw_payload,
                payload_sha256
            FROM raw_data.batches
            WHERE dag_run_id = %s
            """,
            (RUN_ID,)
        )
        row = cur.fetchone()

assert row is not None, "RAW batch not found"

batch_id, group, payload, expected_hash = row

payload = bytes(payload)

assert group == 8
assert hashlib.sha256(payload).hexdigest() == expected_hash

document = json.loads(payload)

assert int(document["group_number"]) == 8

df = pd.DataFrame(document["data"])

report = {
    "batch_id": batch_id,
    "dag_run_id": RUN_ID,
    "group_number": group,
    "source_batch_number": document["batch_number"],
    "records": len(df),
    "columns": len(df.columns),
    "payload_bytes": len(payload),
    "sha256_verified": True,
    "duplicate_rows": int(df.duplicated().sum()),
    "missing_values": {},
    "numeric_profile": {},
    "categorical_profile": {},
    "date_profile": {}
}

markers = [
    "", "nan", "none", "null",
    "nat", "n/a", "na"
]

for col in df.columns:
    series = df[col]

    text_missing = (
        series.astype("string")
        .str.strip()
        .str.lower()
        .isin(markers)
    )

    missing = series.isna() | text_missing

    report["missing_values"][col] = {
        "count": int(missing.sum()),
        "percentage": round(
            float(missing.mean() * 100), 4
        )
    }

numeric_columns = [
    "price", "bed", "bath",
    "acre_lot", "house_size"
]

for col in numeric_columns:
    series = pd.to_numeric(
        df[col], errors="coerce"
    )

    finite = series[
        np.isfinite(series)
    ]

    info = {
        "valid_finite": int(len(finite)),
        "missing_or_invalid": int(series.isna().sum()),
        "infinite": int(np.isinf(series).sum()),
        "negative": int((finite < 0).sum()),
        "zero": int((finite == 0).sum())
    }

    if not finite.empty:
        q1 = float(finite.quantile(0.25))
        q3 = float(finite.quantile(0.75))
        iqr = q3 - q1

        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr

        info.update({
            "min": float(finite.min()),
            "p01": float(finite.quantile(0.01)),
            "q1": q1,
            "median": float(finite.median()),
            "mean": float(finite.mean()),
            "q3": q3,
            "p99": float(finite.quantile(0.99)),
            "max": float(finite.max()),
            "iqr": iqr,
            "iqr_outliers": int(
                ((finite < lower) |
                 (finite > upper)).sum()
            )
        })

    report["numeric_profile"][col] = info

categorical_columns = [
    "brokered_by", "street", "zip_code",
    "city", "state", "status"
]

for col in categorical_columns:
    series = df[col].astype("string").str.strip()

    series = series.mask(
        series.str.lower().isin(markers)
    )

    top = series.value_counts().head(10)

    report["categorical_profile"][col] = {
        "unique_categories": int(series.nunique()),
        "missing": int(series.isna().sum()),
        "top_categories": {
            str(key): int(value)
            for key, value in top.items()
        }
    }

dates = pd.to_datetime(
    df["prev_sold_date"],
    errors="coerce",
    format="mixed"
)

valid_dates = dates.dropna()

report["date_profile"] = {
    "valid_dates": int(dates.notna().sum()),
    "missing_or_invalid": int(dates.isna().sum()),
    "min_date": (
        str(valid_dates.min())
        if not valid_dates.empty else None
    ),
    "max_date": (
        str(valid_dates.max())
        if not valid_dates.empty else None
    )
}

print(
    json.dumps(
        report,
        indent=2,
        ensure_ascii=False,
        allow_nan=False,
        default=str
    )
)
