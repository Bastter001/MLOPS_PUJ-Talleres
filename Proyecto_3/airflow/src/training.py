from src.lineage import log_partition_manifest

import gc
import os
import json
import time

import numpy as np
import mlflow
import mlflow.sklearn

from psycopg2.extras import execute_values

from mlflow.models import infer_signature

from sklearn.dummy import DummyRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.pipeline import Pipeline

from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score,
    mean_absolute_percentage_error
)

from src.database import get_connection

from src.features import (
    FEATURES,
    BASELINE_FEATURES,
    TARGET,
    build_preprocessor
)

from src.datasets import (
    load_clean_dataset,
    dataset_hash
)

from src.splitting import (
    split_dataset,
    describe_partitions
)


def calculate_metrics(y_true, y_pred):

    y_pred = np.asarray(y_pred)

    if not np.isfinite(y_pred).all():
        raise ValueError("Non-finite predictions")

    return {
        "mae": float(
            mean_absolute_error(y_true, y_pred)
        ),
        "rmse": float(
            np.sqrt(
                mean_squared_error(y_true, y_pred)
            )
        ),
        "r2": float(
            r2_score(y_true, y_pred)
        ),
        "mape": float(
            mean_absolute_percentage_error(
                y_true,
                y_pred
            )
        )
    }


def build_model(name, features, policy):

    config = policy["model"]

    if name == "dummy":

        estimator = DummyRegressor(
            strategy="median"
        )

    elif name in (
        "random_forest_a",
        "random_forest_b"
    ):

        estimator = RandomForestRegressor(
            n_estimators=config["n_estimators"],
            max_depth=config["max_depth"],
            min_samples_leaf=config[
                "min_samples_leaf"
            ],
            random_state=config["random_state"],
            n_jobs=config["n_jobs"]
        )

    else:
        raise ValueError(
            f"Unknown model: {name}"
        )

    return Pipeline([
        (
            "preprocessing",
            build_preprocessor(
                policy,
                features=features
            )
        ),
        (
            "model",
            estimator
        )
    ])


def save_dataset_lineage(run_id, partitions):

    rows = []

    for role, df in partitions.items():

        for batch_id, subset in df.groupby(
            "batch_id"
        ):

            rows.append((
                run_id,
                batch_id,
                dataset_hash(subset),
                role
            ))

    with get_connection() as conn:
        with conn.cursor() as cur:

            execute_values(
                cur,
                """
                INSERT INTO audit.model_datasets (
                    mlflow_run_id,
                    batch_id,
                    dataset_hash,
                    dataset_role
                )
                VALUES %s

                ON CONFLICT (
                    mlflow_run_id,
                    batch_id,
                    dataset_role
                )
                DO NOTHING
                """,
                rows
            )


def log_partition_metadata(partitions):

    description = describe_partitions(
        partitions
    )

    mlflow.log_dict(
        description,
        "datasets/partitions.json"
    )

    for role, info in description.items():

        prefix = role.lower()

        mlflow.set_tag(
            prefix + "_dataset_hash",
            info["dataset_hash"]
        )

        mlflow.log_param(
            prefix + "_records",
            info["records"]
        )

    return description


def train_one_model(
    name,
    features,
    partitions,
    policy,
    full_dataset_hash,
    training_reason
):

    train = partitions["TRAIN"]
    validation = partitions["VALIDATION"]
    test = partitions["TEST"]

    X_train = train[features]
    y_train = train[TARGET]

    X_val = validation[features]
    y_val = validation[TARGET]

    X_test = test[features]
    y_test = test[TARGET]

    model = build_model(
        name,
        features,
        policy
    )

    config = policy["model"]

    print(
        "TRAINING_MODEL:",
        name,
        flush=True
    )

    with mlflow.start_run(
        run_name=name
    ) as run:

        run_id = run.info.run_id

        mlflow.set_tags({
            "project": "Proyecto_3",
            "source_group": "8",
            "dataset_layer": "CLEAN",
            "dataset_hash": full_dataset_hash,
            "policy_version": policy[
                "policy_version"
            ],
            "git_commit": os.environ.get(
                "GIT_COMMIT",
                "unknown"
            ),
            "training_reason": training_reason,
            "phase": "initial_model_comparison"
        })

        params = {
            "algorithm": (
                "DummyRegressor"
                if name == "dummy"
                else "RandomForestRegressor"
            ),
            "model_variant": name,
            "features": ",".join(features),
            "number_of_features": len(features),
            "random_state": config[
                "random_state"
            ]
        }

        if name == "dummy":

            params["strategy"] = "median"

        else:

            params.update({
                key: value
                for key, value in config.items()
                if key not in (
                    "algorithm",
                    "random_state"
                )
            })

        params.update({
            "preprocessing_" + key: value
            for key, value
            in policy["preprocessing"].items()
        })

        mlflow.log_params(params)

        mlflow.log_dict(
            policy,
            "configuration/training_policy.json"
        )

        log_partition_metadata(partitions)

        log_partition_manifest(partitions)

        save_dataset_lineage(
            run_id,
            partitions
        )

        start = time.monotonic()

        model.fit(
            X_train,
            y_train
        )

        duration = (
            time.monotonic() - start
        )

        mlflow.log_metric(
            "training_duration_seconds",
            duration
        )

        results = {}

        datasets = {
            "train": (X_train, y_train),
            "validation": (X_val, y_val),
            "test": (X_test, y_test)
        }

        for role, pair in datasets.items():

            X, y = pair

            predictions = model.predict(X)

            metrics = calculate_metrics(
                y,
                predictions
            )

            results[role] = metrics

            mlflow.log_metrics({
                role + "_" + key: value
                for key, value
                in metrics.items()
            })

        example = X_train.head(5)

        model_info = mlflow.sklearn.log_model(
            sk_model=model,
            name="model",
            signature=infer_signature(
                example,
                model.predict(example)
            ),
            input_example=example
        )

        report = {
            "name": name,
            "run_id": run_id,
            "model_uri": model_info.model_uri,
            "features": features,
            "training_duration_seconds": duration,
            "metrics": results
        }

        mlflow.log_dict(
            report,
            "reports/model_evaluation.json"
        )

        print(
            json.dumps(
                report,
                indent=2,
                allow_nan=False
            ),
            flush=True
        )

    del model
    gc.collect()

    print(
        "MODEL_TRAINING_COMPLETE:",
        name,
        flush=True
    )

    return report


def train_initial_models(policy, batch_ids):

    if policy["source_group"] != 8:
        raise ValueError("Invalid source group")

    df = load_clean_dataset(batch_ids)

    minimum = policy[
        "initial_training"
    ]["minimum_accumulated_records"]

    if len(df) < minimum:
        raise RuntimeError(
            "Insufficient CLEAN records"
        )

    full_hash = dataset_hash(df)

    partitions = split_dataset(
        df,
        policy
    )

    description = describe_partitions(
        partitions
    )

    print(
        "===== DATASET PARTITIONS =====",
        flush=True
    )

    print(
        json.dumps(
            description,
            indent=2
        ),
        flush=True
    )

    mlflow.set_tracking_uri(
        os.environ.get(
            "MLFLOW_TRACKING_URI",
            "http://mlflow:5000"
        )
    )

    mlflow.set_experiment(
        os.environ.get(
            "MLFLOW_EXPERIMENT_NAME",
            "proyecto3-real-estate"
        )
    )

    specifications = [
        ("dummy", BASELINE_FEATURES),
        ("random_forest_a", BASELINE_FEATURES),
        ("random_forest_b", FEATURES)
    ]

    reason = (
        "Initial training: sufficient CLEAN data "
        "and no real estate production model"
    )

    results = {}

    for name, features in specifications:

        results[name] = train_one_model(
            name=name,
            features=features,
            partitions=partitions,
            policy=policy,
            full_dataset_hash=full_hash,
            training_reason=reason
        )

    winner = min(
        ("random_forest_a", "random_forest_b"),
        key=lambda name: results[name][
            "metrics"
        ]["validation"]["mae"]
    )

    baseline = results["dummy"][
        "metrics"
    ]["validation"]

    candidate = results[winner][
        "metrics"
    ]["validation"]

    if baseline["mae"] <= 0:
        raise RuntimeError(
            "Invalid baseline MAE"
        )

    if baseline["rmse"] <= 0:
        raise RuntimeError(
            "Invalid baseline RMSE"
        )

    mae_improvement = (
        baseline["mae"] -
        candidate["mae"]
    ) / baseline["mae"]

    rmse_degradation = (
        candidate["rmse"] -
        baseline["rmse"]
    ) / baseline["rmse"]

    promotion = policy["promotion"]

    eligible = (
        mae_improvement >= promotion[
            "minimum_mae_improvement"
        ]
        and
        rmse_degradation <= promotion[
            "maximum_rmse_degradation"
        ]
    )

    report = {
        "source_group": 8,
        "records": len(df),
        "dataset_hash": full_hash,
        "partitions": description,
        "models": results,
        "candidate": winner,
        "candidate_run_id": results[
            winner
        ]["run_id"],
        "candidate_model_uri": results[
            winner
        ]["model_uri"],
        "mae_improvement": mae_improvement,
        "rmse_degradation": rmse_degradation,
        "eligible_for_promotion": eligible,
        "promotion_executed": False
    }

    with mlflow.start_run(
        run_id=results[winner]["run_id"]
    ):

        mlflow.log_dict(
            report,
            "reports/initial_comparison.json"
        )

        mlflow.set_tags({
            "selected_candidate": "true",
            "eligible_for_promotion": str(
                eligible
            ).lower()
        })

        mlflow.log_metrics({
            "baseline_mae_improvement":
                mae_improvement,
            "baseline_rmse_degradation":
                rmse_degradation
        })

    return report
