import math
import random
from uuid import UUID


PROPERTIES = [

    {
        "bed": 3,
        "bath": 2,
        "acre_lot": 0.23,
        "house_size": 1837,
        "state": "Texas",
        "city": "Houston",
        "zip_code": "77001"
    },

    {
        "bed": 4,
        "bath": 3,
        "acre_lot": 0.35,
        "house_size": 2500,
        "state": "Florida",
        "city": "Miami",
        "zip_code": "33101"
    },

    {
        "bed": 2,
        "bath": 1,
        "acre_lot": 0.12,
        "house_size": 1500,
        "state": "California",
        "city": "Los Angeles",
        "zip_code": "90001"
    },

    {
        "bed": 3,
        "bath": 2,
        "acre_lot": 0.20,
        "house_size": 1900,
        "state": "New York",
        "city": "Buffalo",
        "zip_code": "14201"
    },

    {
        "bed": 5,
        "bath": 4,
        "acre_lot": 0.50,
        "house_size": 3200,
        "state": "Arizona",
        "city": "Phoenix",
        "zip_code": "85001"
    }

]


def sample_property():

    return dict(
        random.choice(PROPERTIES)
    )


def validate_prediction(
    result,
    expected_version=None
):

    if not isinstance(result, dict):

        raise ValueError(
            "Response must be an object"
        )

    if result.get("status") != "SUCCESS":

        raise ValueError(
            "Inference status is not SUCCESS"
        )

    prediction = result.get("prediction")

    if (
        isinstance(prediction, bool)
        or not isinstance(
            prediction, (int, float)
        )
        or not math.isfinite(prediction)
        or prediction <= 0
    ):

        raise ValueError(
            "Invalid predicted price"
        )

    if result.get("model_name") != (
        "proyecto3-real-estate-price"
    ):

        raise ValueError(
            "Unexpected model name"
        )

    version = result.get("model_version")

    if not version:

        raise ValueError(
            "Missing model version"
        )

    if (
        expected_version
        and str(version) != str(expected_version)
    ):

        raise ValueError(
            "Unexpected model version"
        )

    if not result.get("mlflow_run_id"):

        raise ValueError(
            "Missing MLflow run ID"
        )

    try:

        UUID(
            str(result.get("inference_id"))
        )

    except (TypeError, ValueError) as exc:

        raise ValueError(
            "Invalid inference ID"
        ) from exc

    latency = result.get("latency_ms")

    if (
        not isinstance(latency, (float, int))
        or not math.isfinite(latency)
        or latency < 0
    ):

        raise ValueError(
            "Invalid server latency"
        )

    return True
