import math


def decide_training(
    policy,
    quality_report,
    accumulated_records,
    production_exists,
    production_training_records=None,
    new_records=0,
    drift_report=None,
    category_report=None,
    performance_report=None
):

    quality_policy = policy["data_quality"]

    retraining = policy["retraining"]

    initial = policy["initial_training"]

    minimum_ratio = quality_policy[
        "minimum_valid_ratio"
    ]

    valid_ratio = float(
        quality_report["valid_ratio"]
    )

    reasons = []

    def result(decision):

        return {
            "decision": decision,
            "reasons": reasons,
            "policy_version": policy[
                "policy_version"
            ],
            "accumulated_records":
                accumulated_records,
            "new_records": new_records,
            "valid_ratio": valid_ratio
        }

    if (
        not math.isfinite(valid_ratio)
        or not 0 <= valid_ratio <= 1
    ):

        raise ValueError(
            "Invalid quality ratio"
        )

    if (
        accumulated_records < 0
        or new_records < 0
        or new_records > accumulated_records
    ):

        raise ValueError(
            "Invalid dataset counts"
        )

    if valid_ratio < minimum_ratio:

        reasons.append({
            "code": "QUALITY_GATE_FAILED",
            "observed": valid_ratio,
            "threshold": minimum_ratio
        })

        return result("SKIP_TRAINING")

    if accumulated_records < initial[
        "minimum_accumulated_records"
    ]:

        reasons.append({
            "code": "INSUFFICIENT_ACCUMULATED_DATA",
            "observed": accumulated_records,
            "threshold": initial[
                "minimum_accumulated_records"
            ]
        })

        return result("SKIP_TRAINING")

    if not production_exists:

        reasons.append({
            "code": "NO_PRODUCTION_MODEL"
        })

        return result("TRAIN")

    minimum_recent = quality_policy[
        "minimum_recent_records"
    ]

    if new_records < minimum_recent:

        reasons.append({
            "code": "INSUFFICIENT_RECENT_DATA",
            "observed": new_records,
            "threshold": minimum_recent
        })

        return result("SKIP_TRAINING")

    if (
        production_training_records is None
        or production_training_records <= 0
    ):

        raise ValueError(
            "Invalid production dataset size"
        )

    growth = (
        accumulated_records
        - production_training_records
    ) / production_training_records

    if growth >= retraining[
        "minimum_data_growth_ratio"
    ]:

        reasons.append({
            "code": "DATA_GROWTH",
            "observed": growth,
            "threshold": retraining[
                "minimum_data_growth_ratio"
            ]
        })

    if drift_report and drift_report.get(
        "drift_detected"
    ):

        reasons.append({
            "code": "DATA_DRIFT",
            "columns": drift_report[
                "significant_drift_columns"
            ],
            "threshold": retraining[
                "psi_threshold"
            ]
        })

    if category_report:

        category_ratio = category_report[
            "new_category_ratio"
        ]

        if category_ratio >= retraining[
            "new_category_ratio_threshold"
        ]:

            reasons.append({
                "code": "NEW_CATEGORIES",
                "observed": category_ratio,
                "threshold": retraining[
                    "new_category_ratio_threshold"
                ]
            })

    if performance_report:

        degradation = performance_report.get(
            "mae_degradation"
        )

        if (
            degradation is not None
            and degradation >= retraining[
                "mae_degradation_threshold"
            ]
        ):

            reasons.append({
                "code": "MODEL_PERFORMANCE_DEGRADATION",
                "observed": degradation,
                "threshold": retraining[
                    "mae_degradation_threshold"
                ]
            })

    if reasons:

        return result("TRAIN")

    reasons.append({
        "code": "NO_RETRAINING_TRIGGER"
    })

    return result("SKIP_TRAINING")
