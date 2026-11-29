import unittest

from src.scenarios import (
    PROPERTIES,
    sample_property,
    validate_prediction
)


class ScenarioTests(unittest.TestCase):

    def setUp(self):

        self.valid = {
            "status": "SUCCESS",
            "prediction": 266277.54,
            "model_name":
                "proyecto3-real-estate-price",
            "model_version": "2",
            "mlflow_run_id": "test-run",
            "inference_id":
                "293e0cbd-66af-4637-8b79-674f7dd9f137",
            "latency_ms": 129.33
        }

    def test_valid_prediction(self):

        self.assertTrue(
            validate_prediction(
                self.valid,
                expected_version="2"
            )
        )

    def test_unexpected_version(self):

        with self.assertRaises(ValueError):

            validate_prediction(
                self.valid,
                expected_version="3"
            )

    def test_invalid_prediction(self):

        for value in (
            None,
            -1,
            0,
            float("nan"),
            float("inf"),
            True
        ):

            with self.subTest(value=value):

                result = dict(self.valid)

                result["prediction"] = value

                with self.assertRaises(ValueError):

                    validate_prediction(result)

    def test_invalid_status(self):

        result = dict(self.valid)

        result["status"] = "ERROR"

        with self.assertRaises(ValueError):

            validate_prediction(result)

    def test_missing_inference_id(self):

        result = dict(self.valid)

        del result["inference_id"]

        with self.assertRaises(ValueError):

            validate_prediction(result)

    def test_missing_run_id(self):

        result = dict(self.valid)

        del result["mlflow_run_id"]

        with self.assertRaises(ValueError):

            validate_prediction(result)

    def test_invalid_latency(self):

        result = dict(self.valid)

        result["latency_ms"] = -1

        with self.assertRaises(ValueError):

            validate_prediction(result)

    def test_property_schema(self):

        expected = {
            "bed",
            "bath",
            "acre_lot",
            "house_size",
            "state",
            "city",
            "zip_code"
        }

        for item in PROPERTIES:

            self.assertEqual(
                set(item),
                expected
            )

    def test_sample_property(self):

        result = sample_property()

        self.assertIn(
            result,
            PROPERTIES
        )

    def test_sample_is_independent(self):

        result = sample_property()

        result["bed"] = -999

        self.assertTrue(
            all(
                item["bed"] >= 0
                for item in PROPERTIES
            )
        )


if __name__ == "__main__":

    unittest.main()
