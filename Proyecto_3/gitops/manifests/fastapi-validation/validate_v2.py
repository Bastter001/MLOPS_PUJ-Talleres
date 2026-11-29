import asyncio
import math
import os

from concurrent.futures import ThreadPoolExecutor

import httpx
import mlflow.sklearn
import numpy as np
import pandas as pd

from src import app as api
from src import settings

from src.database import check_database, close_pool
from src.concurrency import InferenceAdmission
from src.model_manager import ModelManager


PAYLOAD = {
    "bed": 3,
    "bath": 2,
    "acre_lot": 0.23,
    "house_size": 1837,
    "state": "Texas",
    "city": "Houston",
    "zip_code": "77001"
}

EXPECTED_SHA = (
    "8fb2a287bb3862cd39d68fc615e73ef8ae890ef9"
)

EXPECTED_RUN = (
    "d97353de7b0345b9a3c1a5dc43344afa"
)


def validate_identity():

    assert os.environ["GIT_COMMIT"] == EXPECTED_SHA
    assert os.getuid() == 10001

    assert settings.MAX_CONCURRENT_INFERENCES == 4
    assert settings.DB_POOL_MAX == 10
    assert settings.MODEL_INFERENCE_N_JOBS == 1

    print("IMAGE_IDENTITY: SUCCESS")


def validate_model():

    assert api.manager.refresh()

    snapshot = api.manager.snapshot()

    assert snapshot is not None
    assert snapshot.version == "2"
    assert snapshot.run_id == EXPECTED_RUN

    print("CHAMPION_V2_LOAD: SUCCESS")

    model = mlflow.sklearn.load_model(
        "models:/proyecto3-real-estate-price/2"
    )

    frame = pd.DataFrame([PAYLOAD])

    original = model.predict(frame)

    ModelManager.configure_inference(model)

    optimized = model.predict(frame)

    np.testing.assert_allclose(
        original,
        optimized,
        rtol=1e-10,
        atol=1e-6
    )

    print("ORIGINAL_PREDICTION:", float(original[0]))
    print("OPTIMIZED_PREDICTION:", float(optimized[0]))

    print("PREDICTION_EQUIVALENCE: SUCCESS")


def validate_database():

    assert check_database()

    with ThreadPoolExecutor(max_workers=10) as executor:

        results = list(
            executor.map(
                lambda _: check_database(),
                range(30)
            )
        )

    assert all(results)

    print("DATABASE_CONCURRENT_CHECKS:", len(results))
    print("DATABASE_POOL: SUCCESS")


async def validate_http():

    transport = httpx.ASGITransport(app=api.app)

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://validation"
    ) as client:

        response = await client.get("/health")
        assert response.status_code == 200

        print("HEALTH: SUCCESS")

        response = await client.get("/ready")
        assert response.status_code == 200

        print("READINESS: SUCCESS")

        response = await client.get("/model-info")
        response.raise_for_status()

        assert response.json()["version"] == "2"

        print("MODEL_INFO: SUCCESS")

        response = await client.post(
            "/predict",
            json=PAYLOAD
        )

        assert response.status_code == 200, response.text

        result = response.json()

        assert result["status"] == "SUCCESS"
        assert result["model_version"] == "2"
        assert result["mlflow_run_id"] == EXPECTED_RUN
        assert math.isfinite(result["prediction"])
        assert result["prediction"] > 0

        print("PREDICTION_RESULT:", result)
        print("HTTP_PREDICTION: SUCCESS")

        response = await client.post(
            "/predict",
            json={}
        )

        assert response.status_code == 422

        print("HTTP_VALIDATION_ERROR: SUCCESS")

        original_admission = api.admission

        controller = InferenceAdmission(1, 0.1)

        api.admission = controller

        try:

            async with controller.slot():

                response = await client.get("/health")

                assert response.status_code == 200

                print("HEALTH_DURING_OVERLOAD: SUCCESS")

                response = await client.post(
                    "/predict",
                    json=PAYLOAD
                )

                assert response.status_code == 429
                assert response.headers["Retry-After"] == "2"

                print("HTTP_CONTROLLED_OVERLOAD: SUCCESS")

        finally:

            api.admission = original_admission

        response = await client.get("/metrics")

        assert response.status_code == 200

        for metric in (
            "inference_active",
            "inference_overload_total",
            "inference_admission_wait_seconds",
            "inference_audit_errors_total"
        ):

            assert metric in response.text

        assert "inference_audit_errors_total 0.0" in response.text

        assert "inference_active 0.0" in response.text

        print("METRICS: SUCCESS")


def main():

    try:

        validate_identity()
        validate_model()
        validate_database()

        asyncio.run(validate_http())

        print("FASTAPI_V2_VALIDATION: SUCCESS")

    finally:

        close_pool()


if __name__ == "__main__":
    main()
