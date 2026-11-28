import math
import os

import mlflow

from mlflow.tracking import MlflowClient


MODEL_NAME = os.environ.get(
    "REGISTERED_MODEL_NAME",
    "proyecto3-real-estate-price"
)

MODEL_ALIAS = os.environ.get(
    "MODEL_ALIAS",
    "champion"
)


def get_client():

    uri = os.environ.get(
        "MLFLOW_TRACKING_URI",
        "http://mlflow:5000"
    )

    mlflow.set_tracking_uri(uri)

    return MlflowClient()


def get_production_version(client):

    models = client.search_registered_models(
        filter_string=f"name = '{MODEL_NAME}'"
    )

    for model in models:

        if model.name == MODEL_NAME:

            if MODEL_ALIAS not in model.aliases:
                return None

            return client.get_model_version_by_alias(
                MODEL_NAME,
                MODEL_ALIAS
            )

    return None


def evaluate_promotion(
    candidate_metrics,
    reference_metrics,
    policy
):

    for metrics in (
        candidate_metrics,
        reference_metrics
    ):

        for key in ("mae", "rmse"):

            value = float(metrics[key])

            if (
                not math.isfinite(value)
                or value < 0
            ):
                raise ValueError(
                    f"Invalid metric: {key}"
                )

    if reference_metrics["mae"] <= 0:

        raise ValueError("Invalid reference MAE")

    if reference_metrics["rmse"] <= 0:

        raise ValueError("Invalid reference RMSE")

    improvement = (
        reference_metrics["mae"]
        - candidate_metrics["mae"]
    ) / reference_metrics["mae"]

    degradation = (
        candidate_metrics["rmse"]
        - reference_metrics["rmse"]
    ) / reference_metrics["rmse"]

    config = policy["promotion"]

    mae_pass = (
        improvement >= config[
            "minimum_mae_improvement"
        ]
    )

    rmse_pass = (
        degradation <= config[
            "maximum_rmse_degradation"
        ]
    )

    approved = mae_pass and rmse_pass

    return {
        "mae_improvement": improvement,
        "rmse_degradation": degradation,
        "mae_pass": mae_pass,
        "rmse_pass": rmse_pass,
        "approved": approved,
        "decision": (
            "PROMOTE"
            if approved else "REJECT"
        )
    }


def register_candidate(
    model_uri,
    run_id,
    dataset_hash
):

    client = get_client()

    run = client.get_run(run_id)

    if run.info.status != "FINISHED":

        raise RuntimeError(
            "Candidate run is not finished"
        )

    if run.data.tags.get(
        "dataset_hash"
    ) != dataset_hash:

        raise RuntimeError(
            "Candidate dataset hash mismatch"
        )

    if not model_uri.startswith("models:/m-"):

        raise ValueError(
            "Expected an MLflow logged model URI"
        )

    model_id = model_uri.split("/", 1)[1]

    logged_model = client.get_logged_model(
        model_id
    )

    if logged_model.source_run_id != run_id:

        raise RuntimeError(
            "Logged model source run mismatch"
        )

    versions = client.search_model_versions(
        filter_string=f"name = '{MODEL_NAME}'"
    )

    matches = [
        version for version in versions
        if (
            version.run_id == run_id
            and (
                getattr(version, "model_id", None)
                == model_id

                or version.tags.get(
                    "logged_model_id"
                ) == model_id

                or version.source == model_uri

                or version.source
                == logged_model.artifact_location
            )
        )
    ]

    if len(matches) > 1:

        raise RuntimeError(
            "Multiple matching candidate versions"
        )

    if matches:

        version = matches[0]

    else:

        version = mlflow.register_model(
            model_uri=model_uri,
            name=MODEL_NAME,
            await_registration_for=300,
            tags={
                "logged_model_id": model_id,
                "source_group": "8",
                "dataset_hash": dataset_hash,
                "candidate_run_id": run_id
            }
        )

    version = client.get_model_version(
        MODEL_NAME,
        version.version
    )

    if version.status != "READY":

        raise RuntimeError(
            "Registered candidate is not ready"
        )

    return {
        "model_name": MODEL_NAME,
        "model_version": str(version.version),
        "run_id": run_id,
        "model_id": model_id,
        "dataset_hash": dataset_hash,
        "status": version.status
    }




def compare_initial_candidate(
    candidate_run_id,
    baseline_run_id,
    policy,
    dataset_role="test"
):

    if dataset_role not in ("validation", "test"):

        raise ValueError(
            "Invalid evaluation dataset"
        )

    client = get_client()

    candidate = client.get_run(
        candidate_run_id
    )

    baseline = client.get_run(
        baseline_run_id
    )

    for run in (candidate, baseline):

        if run.info.status != "FINISHED":

            raise RuntimeError(
                "Evaluation run not finished"
            )

        if run.data.tags.get(
            "source_group"
        ) != "8":

            raise RuntimeError(
                "Unexpected source group"
            )

    if (
        candidate.info.experiment_id
        != baseline.info.experiment_id
    ):

        raise RuntimeError(
            "Runs belong to different experiments"
        )

    if baseline.data.params.get(
        "algorithm"
    ) != "DummyRegressor":

        raise RuntimeError(
            "Invalid initial reference model"
        )

    if candidate.data.tags.get(
        "selected_candidate"
    ) != "true":

        raise RuntimeError(
            "Run is not the selected candidate"
        )

    hash_tag = (
        dataset_role + "_dataset_hash"
    )

    candidate_hash = (
        candidate.data.tags.get(hash_tag)
    )

    baseline_hash = (
        baseline.data.tags.get(hash_tag)
    )

    if (
        not candidate_hash
        or candidate_hash != baseline_hash
    ):

        raise RuntimeError(
            "Evaluation dataset mismatch"
        )

    candidate_metrics = {
        key: float(
            candidate.data.metrics[
                dataset_role + "_" + key
            ]
        )
        for key in ("mae", "rmse")
    }

    baseline_metrics = {
        key: float(
            baseline.data.metrics[
                dataset_role + "_" + key
            ]
        )
        for key in ("mae", "rmse")
    }

    result = evaluate_promotion(
        candidate_metrics,
        baseline_metrics,
        policy
    )

    result.update({
        "comparison_type": "INITIAL_BASELINE",
        "candidate_run_id": candidate_run_id,
        "reference_run_id": baseline_run_id,
        "dataset_role": dataset_role.upper(),
        "dataset_hash": candidate_hash,
        "candidate_metrics": candidate_metrics,
        "reference_metrics": baseline_metrics
    })

    return result
