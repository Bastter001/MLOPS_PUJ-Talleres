import os
import json
import runpy

from pathlib import Path

from src.database import get_connection

from src.production import (
    get_production_reference,
    reconstruct_production_partitions,
    evaluate_production_on_data
)

from src.datasets import dataset_hash

from src.drift import (
    detect_new_categories,
    detect_data_drift
)

from src.decision import decide_training

from src.incremental import (
    build_incremental_partitions
)

from src.registry import evaluate_promotion


POLICY_PATH = Path(
    "/opt/airflow/proyecto3-config/"
    "training_policy.json"
)

assert os.environ["GIT_COMMIT"] == (
    os.environ["EXPECTED_GIT_SHA"]
)

with POLICY_PATH.open() as file:
    policy = json.load(file)

assert policy["source_group"] == 8

print("IMAGE_METADATA: OK", flush=True)


def database_state():

    queries = {
        "raw_batches":
            "SELECT COUNT(*) FROM raw_data.batches",

        "clean_records":
            "SELECT COUNT(*) FROM clean_data.properties",

        "training_history":
            "SELECT COUNT(*) FROM audit.training_history",

        "validation_reports":
            "SELECT COUNT(*) FROM audit.validation_reports",

        "dataset_lineage":
            "SELECT COUNT(*) FROM audit.model_datasets"
    }

    result = {}

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute(
                "SET TRANSACTION READ ONLY"
            )

            for name, query in queries.items():

                cur.execute(query)

                result[name] = cur.fetchone()[0]

    return result


before = database_state()

assert before["raw_batches"] == 1
assert before["clean_records"] == 73784

print(
    "DATABASE_BEFORE:",
    json.dumps(before),
    flush=True
)

dag = runpy.run_path(
    "/opt/airflow/dags/real_estate_mlops.py"
)["dag"]

assert len(dag.tasks) == 19

assert dag.max_active_runs == 1

assert dag.get_task(
    "fetch_batch_from_api"
).retries == 0

assert dag.get_task(
    "decide_training"
).downstream_task_ids == {
    "train_candidate_model",
    "skip_training"
}

assert dag.get_task(
    "decide_promotion"
).downstream_task_ids == {
    "promote_model",
    "reject_model"
}

print("DAG_IMPORT: SUCCESS", flush=True)
print("TASK_COUNT:", len(dag.tasks))
print("DAG_BRANCHES: OK", flush=True)


reference = get_production_reference()

assert reference is not None
assert reference["version"] == "1"

assert reference["dataset_records"] == 73784

assert reference[
    "accumulated_clean_records_at_training"
] == 73784

print(
    "PRODUCTION_REFERENCE:",
    json.dumps(reference, indent=2),
    flush=True
)

partitions = reconstruct_production_partitions(
    reference
)

expected = {
    "TRAIN": 51648,
    "VALIDATION": 11068,
    "TEST": 11068
}

for role, frame in partitions.items():

    assert len(frame) == expected[role]

    assert dataset_hash(frame) == reference[
        role.lower() + "_dataset_hash"
    ]

    print(
        "PARTITION_VERIFIED:",
        role,
        len(frame),
        dataset_hash(frame),
        flush=True
    )

print(
    "PRODUCTION_PARTITIONS: SUCCESS",
    flush=True
)

import math


performance = evaluate_production_on_data(
    reference,
    partitions["TEST"]
)

for key in ("mae", "rmse"):

    observed = performance[
        "current_metrics"
    ][key]

    expected_value = reference[
        "historical_test_metrics"
    ][key]

    assert math.isclose(
        observed,
        expected_value,
        rel_tol=1e-8,
        abs_tol=1e-6
    )

print(
    "PRODUCTION_METRICS:",
    json.dumps(performance, indent=2),
    flush=True
)

print(
    "PRODUCTION_METRICS_REPRODUCED: SUCCESS",
    flush=True
)


historical = partitions["TRAIN"]

stable = historical.copy()

shifted = historical.copy()

shifted["house_size"] = (
    shifted["house_size"] * 5
)

shifted["city"] = "SyntheticUnknownCity"


stable_drift = detect_data_drift(
    historical,
    stable,
    policy
)

assert stable_drift[
    "drift_detected"
] is False

stable_categories = detect_new_categories(
    historical,
    stable
)

assert stable_categories[
    "new_category_ratio"
] == 0


shifted_drift = detect_data_drift(
    historical,
    shifted,
    policy
)

assert shifted_drift[
    "drift_detected"
] is True

assert "house_size" in shifted_drift[
    "significant_drift_columns"
]

shifted_categories = detect_new_categories(
    historical,
    shifted
)

assert shifted_categories[
    "new_category_ratio"
] == 1.0


print(
    "STABLE_DISTRIBUTION:",
    json.dumps(stable_drift, indent=2)
)

print(
    "SHIFTED_DISTRIBUTION:",
    json.dumps(shifted_drift, indent=2)
)

print(
    "NEW_CATEGORIES:",
    json.dumps(shifted_categories, indent=2)
)

print(
    "DRIFT_INTEGRATION: SUCCESS",
    flush=True
)


common = {
    "policy": policy,
    "quality_report": {
        "valid_ratio": 1.0
    },
    "accumulated_records": 75000,
    "production_exists": True,
    "production_training_records": 73784,
    "new_records": 1216
}


skip = decide_training(
    **common,
    drift_report=stable_drift,
    category_report=stable_categories,
    performance_report={
        "mae_degradation": 0.0
    }
)

assert skip["decision"] == "SKIP_TRAINING"


train = decide_training(
    **common,
    drift_report=shifted_drift,
    category_report=shifted_categories,
    performance_report={
        "mae_degradation": 0.20
    }
)

assert train["decision"] == "TRAIN"


failed_quality = decide_training(
    **{
        **common,
        "quality_report": {
            "valid_ratio": 0.60
        }
    },
    drift_report=shifted_drift
)

assert failed_quality[
    "decision"
] == "SKIP_TRAINING"


print(
    "SKIP_SCENARIO:",
    json.dumps(skip, indent=2)
)

print(
    "TRAIN_SCENARIO:",
    json.dumps(train, indent=2)
)

print(
    "QUALITY_FAILURE_SCENARIO:",
    json.dumps(failed_quality, indent=2)
)

print(
    "TRAINING_DECISION_INTEGRATION: SUCCESS",
    flush=True
)


import hashlib


synthetic = partitions[
    "VALIDATION"
].head(1000).copy()

synthetic["batch_id"] = "synthetic-validation"

synthetic["row_hash"] = [
    hashlib.sha256(
        ("synthetic-" + value).encode()
    ).hexdigest()
    for value in synthetic["row_hash"]
]

candidate_parts, partition_report = (
    build_incremental_partitions(
        partitions,
        synthetic,
        policy
    )
)

assert len(
    candidate_parts["TRAIN"]
) == 51648 + 700

assert len(
    candidate_parts["VALIDATION"]
) == 150

assert len(
    candidate_parts["TEST"]
) == 150

assert not (
    set(partitions["TEST"]["row_hash"])
    & set(candidate_parts["TRAIN"]["row_hash"])
)

assert not (
    set(candidate_parts["TEST"]["row_hash"])
    & set(candidate_parts["TRAIN"]["row_hash"])
)

print(
    "INCREMENTAL_PARTITIONS:",
    json.dumps(partition_report, indent=2),
    flush=True
)

print(
    "INCREMENTAL_PARTITIONS: SUCCESS",
    flush=True
)


reference_metrics = {
    "mae": 50000.0,
    "rmse": 65000.0
}

approved = evaluate_promotion(
    {
        "mae": 45000.0,
        "rmse": 61000.0
    },
    reference_metrics,
    policy
)

rejected = evaluate_promotion(
    {
        "mae": 49500.0,
        "rmse": 64000.0
    },
    reference_metrics,
    policy
)

assert approved["decision"] == "PROMOTE"

assert rejected["decision"] == "REJECT"

print(
    "PROMOTION_SCENARIO:",
    json.dumps(approved, indent=2)
)

print(
    "REJECTION_SCENARIO:",
    json.dumps(rejected, indent=2)
)

print(
    "PROMOTION_POLICY_INTEGRATION: SUCCESS",
    flush=True
)


after = database_state()

assert before == after

final_reference = get_production_reference()

assert final_reference["version"] == "1"

assert final_reference["run_id"] == (
    reference["run_id"]
)

print(
    "DATABASE_AFTER:",
    json.dumps(after),
    flush=True
)

print("DATABASE_UNCHANGED: OK")

print("PRODUCTION_MODEL_UNCHANGED: OK")

print(
    "INCREMENTAL_PIPELINE_VALIDATION: SUCCESS",
    flush=True
)
