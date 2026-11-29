import os

from locust import (
    HttpUser,
    between,
    task
)

from src.scenarios import (
    sample_property,
    validate_prediction
)


from src.diagnostics import classify_http_failure


EXPECTED_VERSION = os.getenv(
    "EXPECTED_MODEL_VERSION",
    ""
)


class RealEstateUser(HttpUser):

    host = os.getenv(
        "INFERENCE_API_URL",
        "http://inference-api:8000"
    )

    wait_time = between(1, 3)

    @task
    def predict_property(self):

        payload = sample_property()

        with self.client.post(
            "/predict",
            json=payload,
            name="POST /predict",
            timeout=(5, 15),
            catch_response=True
        ) as response:

            if response.status_code != 200:

                response.failure(
                    classify_http_failure(
                        response.status_code,
                        getattr(response, "error", None)
                    )
                )

                return

            try:

                result = response.json()

                validate_prediction(
                    result,
                    expected_version=EXPECTED_VERSION
                )

            except (ValueError, TypeError) as exc:

                response.failure(
                    f"INVALID_RESPONSE: {exc}"
                )

                return

            response.success()


from locust import events
from src.final_stats import export_final_stats


@events.quitting.add_listener
def save_final_statistics(environment, **kwargs):

    export_final_stats(environment)
