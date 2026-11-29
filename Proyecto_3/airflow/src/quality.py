import hashlib
import json
import math

from collections import Counter
from datetime import date
from decimal import Decimal, InvalidOperation

import numpy as np


VERSION = "v1"

EXPECTED_COLUMNS = (
    "brokered_by", "status", "price",
    "bed", "bath", "acre_lot",
    "street", "city", "state",
    "zip_code", "house_size",
    "prev_sold_date"
)

NUMERIC_COLUMNS = (
    "price", "bed", "bath",
    "acre_lot", "house_size"
)

IDENTIFIER_COLUMNS = (
    "brokered_by", "street", "zip_code"
)

TEXT_COLUMNS = (
    "status", "city", "state"
)

MISSING_MARKERS = {
    "", "nan", "none", "null",
    "nat", "n/a", "na"
}


def normalize_text(value):
    if value is None:
        return None

    text = str(value).strip()

    if text.lower() in MISSING_MARKERS:
        return None

    return text


def normalize_identifier(value):
    text = normalize_text(value)

    if text is None:
        return None

    try:
        number = Decimal(text)

        if not number.is_finite():
            return None

        if number < 0:
            return None

        if number != number.to_integral_value():
            return None

        return str(int(number))

    except (InvalidOperation, ValueError):
        return None


def normalize_number(value):
    if isinstance(value, bool):
        return None

    try:
        number = float(value)

        if not math.isfinite(number):
            return None

        if number < 0:
            return None

        return number

    except (TypeError, ValueError, OverflowError):
        return None


def normalize_date(value):
    text = normalize_text(value)

    if text is None:
        return None

    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return None


def row_digest(record):
    canonical = json.dumps(
        record,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":")
    )

    return hashlib.sha256(
        canonical.encode("utf-8")
    ).hexdigest()


def prepare_records(records):
    if not isinstance(records, list):
        raise ValueError("Expected a list of records")

    if not records:
        raise ValueError("Empty batch")

    expected = set(EXPECTED_COLUMNS)

    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(
                f"Invalid record structure at {index}"
            )

        if set(record) != expected:
            raise ValueError(
                f"Schema mismatch at record {index}"
            )

    valid_records = []
    seen = set()

    nulls = Counter()
    rejected = Counter()

    duplicates = 0

    for record in records:

        clean = {}

        for column in NUMERIC_COLUMNS:
            clean[column] = normalize_number(
                record[column]
            )

        if (
            clean["price"] is None
            or clean["price"] <= 0
        ):
            rejected["invalid_price"] += 1
            continue

        for column in IDENTIFIER_COLUMNS:
            clean[column] = normalize_identifier(
                record[column]
            )

        for column in TEXT_COLUMNS:
            clean[column] = normalize_text(
                record[column]
            )

        clean["prev_sold_date"] = normalize_date(
            record["prev_sold_date"]
        )

        digest = row_digest(clean)

        if digest in seen:
            duplicates += 1
            continue

        seen.add(digest)

        for column, value in clean.items():
            if value is None:
                nulls[column] += 1

        clean["row_hash"] = digest

        valid_records.append(clean)

    received = len(records)
    valid = len(valid_records)

    outliers = {}

    for column in NUMERIC_COLUMNS:

        values = np.array([
            row[column]
            for row in valid_records
            if row[column] is not None
        ], dtype=float)

        if values.size == 0:
            outliers[column] = None
            continue

        q1, q3 = np.quantile(
            values, [0.25, 0.75]
        )

        iqr = q3 - q1
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr

        count = int(
            ((values < lower) |
             (values > upper)).sum()
        )

        outliers[column] = {
            "lower": float(lower),
            "upper": float(upper),
            "count": count
        }

    report = {
        "transformation_version": VERSION,
        "records_received": received,
        "records_valid": valid,
        "records_rejected": sum(rejected.values()),
        "rejection_reasons": dict(rejected),
        "duplicate_rows": duplicates,

        "rejected_ratio": (
            sum(rejected.values()) / received
        ),

        "duplicate_ratio": (
            duplicates / received
        ),

        "accounted_records": (
            valid + duplicates + sum(rejected.values())
        ),

        "valid_ratio": valid / received,
        "training_quality_gate": (
            valid / received >= 0.80
        ),
        "nulls_after_normalization": {
            column: nulls[column]
            for column in EXPECTED_COLUMNS
        },
        "outliers": outliers
    }

    if report["accounted_records"] != received:
        raise RuntimeError(
            "Quality accounting mismatch"
        )

    return valid_records, report
