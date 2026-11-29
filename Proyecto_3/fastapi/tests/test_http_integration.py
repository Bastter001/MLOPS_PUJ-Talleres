import asyncio
import unittest

from types import SimpleNamespace
from unittest.mock import patch

import httpx

from src import app as api
from src.concurrency import InferenceAdmission


PAYLOAD = {
    "bed": 3,
    "bath": 2,
    "acre_lot": 0.23,
    "house_size": 1837,
    "state": "Texas",
    "city": "Houston",
    "zip_code": "77001"
}

SNAPSHOT = SimpleNamespace(
    version="2",
    run_id="test-run"
)

INFERENCE_ID = (
    "293e0cbd-66af-4637-8b79-674f7dd9f137"
)


class HTTPIntegrationTests(
    unittest.IsolatedAsyncioTestCase
):

    async def asyncSetUp(self):

        transport = httpx.ASGITransport(
            app=api.app
        )

        self.client = httpx.AsyncClient(
            transport=transport,
            base_url="http://test"
        )

        self.admission = InferenceAdmission(
            capacity=4,
            timeout_seconds=0.05
        )

        self.patcher = patch.object(
            api,
            "admission",
            self.admission
        )

        self.patcher.start()

        self.addCleanup(self.patcher.stop)

    async def asyncTearDown(self):

        await self.client.aclose()

    async def test_health(self):

        response = await self.client.get(
            "/health"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    async def test_readiness(self):

        with patch.object(
            api.manager, "snapshot",
            return_value=SNAPSHOT
        ):

            with patch.object(
                api, "check_database",
                return_value=True
            ):

                response = await self.client.get(
                    "/ready"
                )

        self.assertEqual(response.status_code, 200)

    async def test_successful_prediction(self):

        with patch.object(
            api.manager,
            "predict",
            return_value=(266277.54, SNAPSHOT)
        ):

            with patch.object(
                api,
                "save_inference",
                return_value=INFERENCE_ID
            ) as save:

                response = await self.client.post(
                    "/predict", json=PAYLOAD
                )

        self.assertEqual(response.status_code, 200)

        result = response.json()

        self.assertEqual(result["status"], "SUCCESS")
        self.assertEqual(result["model_version"], "2")
        self.assertEqual(result["inference_id"], INFERENCE_ID)

        save.assert_called_once()

        self.assertEqual(
            save.call_args.kwargs["status"],
            "SUCCESS"
        )

    async def test_invalid_input_is_audited(self):

        with patch.object(
            api, "save_inference",
            return_value=INFERENCE_ID
        ) as save:

            response = await self.client.post(
                "/predict", json={}
            )

        self.assertEqual(response.status_code, 422)

        save.assert_called_once()

        self.assertEqual(
            save.call_args.kwargs["status"],
            "VALIDATION_ERROR"
        )

    async def test_overload_is_audited(self):

        controller = InferenceAdmission(1, 0.02)

        with patch.object(
            api, "admission",
            controller
        ):

            with patch.object(
                api.manager, "snapshot",
                return_value=SNAPSHOT
            ):

                with patch.object(
                    api, "save_inference",
                    return_value=INFERENCE_ID
                ) as save:

                    async with controller.slot():

                        response = await self.client.post(
                            "/predict",
                            json=PAYLOAD
                        )

        self.assertEqual(response.status_code, 429)

        self.assertEqual(
            response.headers["Retry-After"],
            "2"
        )

        save.assert_called_once()

        self.assertEqual(
            save.call_args.kwargs["status"],
            "OVERLOADED"
        )

    async def test_audit_failure_returns_503(self):

        with patch.object(
            api.manager,
            "predict",
            return_value=(266277.54, SNAPSHOT)
        ):

            with patch.object(
                api,
                "save_inference",
                side_effect=RuntimeError("DB unavailable")
            ):

                response = await self.client.post(
                    "/predict", json=PAYLOAD
                )

        self.assertEqual(response.status_code, 503)

    async def test_health_during_saturation(self):

        controller = InferenceAdmission(1, 0.05)

        with patch.object(
            api, "admission", controller
        ):

            async with controller.slot():

                response = await asyncio.wait_for(
                    self.client.get("/health"),
                    timeout=1
                )

        self.assertEqual(response.status_code, 200)

    async def test_metrics_available(self):

        response = await self.client.get("/metrics")

        self.assertEqual(response.status_code, 200)

        self.assertIn(
            "inference_active",
            response.text
        )

        self.assertIn(
            "inference_overload_total",
            response.text
        )


if __name__ == "__main__":
    unittest.main()
