import numpy as np
import pandas as pd

from scipy.spatial.distance import jensenshannon

from src.features import (
    NUMERIC_FEATURES,
    CATEGORICAL_FEATURES,
    TARGET
)


EPSILON = 1e-6


def population_stability_index(
    reference,
    current,
    bins=10
):

    reference = pd.to_numeric(
        reference,
        errors="coerce"
    ).to_numpy(dtype=float)

    current = pd.to_numeric(
        current,
        errors="coerce"
    ).to_numpy(dtype=float)

    reference = reference[
        np.isfinite(reference)
    ]

    current = current[
        np.isfinite(current)
    ]

    if not len(reference) or not len(current):
        return None

    quantiles = np.quantile(
        reference,
        np.linspace(0, 1, bins + 1)
    )

    unique = np.unique(quantiles)

    distinct_reference = np.unique(reference)

    if 2 <= len(distinct_reference) <= bins:

        ref_counts = np.array([
            np.sum(reference == value)
            for value in distinct_reference
        ] + [0], dtype=float)

        cur_counts = np.array([
            np.sum(current == value)
            for value in distinct_reference
        ] + [
            np.sum(
                ~np.isin(current, distinct_reference)
            )
        ], dtype=float)

    elif len(unique) == 1:

        value = unique[0]

        ref_counts = np.array([
            np.sum(reference < value),
            np.sum(reference == value),
            np.sum(reference > value)
        ], dtype=float)

        cur_counts = np.array([
            np.sum(current < value),
            np.sum(current == value),
            np.sum(current > value)
        ], dtype=float)

    else:

        edges = np.concatenate([
            [-np.inf],
            unique[1:-1],
            [np.inf]
        ])

        ref_counts = np.histogram(
            reference,
            bins=edges
        )[0].astype(float)

        cur_counts = np.histogram(
            current,
            bins=edges
        )[0].astype(float)

    ref_p = (
        ref_counts + EPSILON
    ) / (
        ref_counts.sum()
        + EPSILON * len(ref_counts)
    )

    cur_p = (
        cur_counts + EPSILON
    ) / (
        cur_counts.sum()
        + EPSILON * len(cur_counts)
    )

    psi = np.sum(
        (cur_p - ref_p)
        * np.log(cur_p / ref_p)
    )

    return float(psi)


def categorical_drift(
    reference,
    current
):

    reference = (
        reference.dropna()
        .astype(str)
    )

    current = (
        current.dropna()
        .astype(str)
    )

    if reference.empty or current.empty:
        return None

    categories = sorted(
        set(reference) | set(current)
    )

    ref_distribution = (
        reference.value_counts(
            normalize=True
        ).reindex(
            categories,
            fill_value=0
        )
    )

    cur_distribution = (
        current.value_counts(
            normalize=True
        ).reindex(
            categories,
            fill_value=0
        )
    )

    distance = jensenshannon(
        ref_distribution.to_numpy(),
        cur_distribution.to_numpy(),
        base=2
    )

    return float(distance)


def detect_new_categories(
    reference,
    current,
    columns=None
):

    if current.empty:
        raise ValueError("Current dataset is empty")

    if columns is None:
        columns = CATEGORICAL_FEATURES

    report = {}

    affected_rows = np.zeros(
        len(current),
        dtype=bool
    )

    for column in columns:

        known = set(
            reference[column]
            .dropna()
            .astype(str)
        )

        observed = set(
            current[column]
            .dropna()
            .astype(str)
        )

        new_categories = (
            observed - known
        )

        mask = (
            current[column]
            .astype("string")
            .isin(new_categories)
            .fillna(False)
            .to_numpy(dtype=bool)
        )

        affected_rows |= mask

        report[column] = {
            "reference_categories": len(known),
            "current_categories": len(observed),
            "new_categories_count": len(
                new_categories
            ),
            "new_categories_sample": sorted(
                new_categories
            )[:25],
            "affected_records": int(
                mask.sum()
            ),
            "affected_ratio": float(
                mask.mean()
            )
        }

    return {
        "current_records": len(current),
        "affected_records": int(
            affected_rows.sum()
        ),
        "new_category_ratio": float(
            affected_rows.mean()
        ),
        "columns": report
    }


def detect_data_drift(
    reference,
    current,
    policy
):

    if reference.empty or current.empty:

        raise ValueError(
            "Empty dataset for drift analysis"
        )

    threshold = policy[
        "retraining"
    ]["psi_threshold"]

    numeric = {}

    for column in (
        NUMERIC_FEATURES + [TARGET]
    ):

        psi = population_stability_index(
            reference[column],
            current[column]
        )

        numeric[column] = {
            "psi": psi,
            "significant_drift": (
                psi is not None
                and psi >= threshold
            )
        }

    categorical = {}

    for column in CATEGORICAL_FEATURES:

        categorical[column] = {
            "jensen_shannon_distance":
                categorical_drift(
                    reference[column],
                    current[column]
                )
        }

    significant = [
        column
        for column, result
        in numeric.items()
        if result["significant_drift"]
    ]

    unavailable = [
        column
        for column, result
        in numeric.items()
        if result["psi"] is None
    ]

    return {
        "reference_records": len(reference),
        "current_records": len(current),
        "psi_threshold": threshold,
        "numeric": numeric,
        "categorical": categorical,
        "significant_drift_columns": significant,
        "unavailable_numeric_columns": unavailable,
        "drift_detected": bool(significant)
    }
