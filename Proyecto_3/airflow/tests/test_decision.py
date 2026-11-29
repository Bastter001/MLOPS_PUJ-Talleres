import unittest

from src.decision import decide_training


POLICY = {
    "policy_version": "1.0",
    "data_quality": {
        "minimum_valid_ratio": 0.80,
        "minimum_recent_records": 100
    },
    "initial_training": {
        "minimum_accumulated_records": 1000
    },
    "retraining": {
        "minimum_data_growth_ratio": 0.20,
        "psi_threshold": 0.25,
        "new_category_ratio_threshold": 0.05,
        "mae_degradation_threshold": 0.10
    }
}


class DecisionTests(unittest.TestCase):

    def evaluate(self, **overrides):

        arguments = {
            "policy": POLICY,
            "quality_report": {
                "valid_ratio": 1.0
            },
            "accumulated_records": 75000,
            "production_exists": True,
            "production_training_records": 73784,
            "new_records": 1216
        }

        arguments.update(overrides)

        return decide_training(
            **arguments
        )

    def test_initial_training(self):

        result = self.evaluate(
            production_exists=False
        )

        self.assertEqual(
            result["decision"], "TRAIN"
        )

    def test_quality_failure(self):

        result = self.evaluate(
            quality_report={
                "valid_ratio": 0.60
            }
        )

        self.assertEqual(
            result["decision"], "SKIP_TRAINING"
        )

    def test_insufficient_data(self):

        result = self.evaluate(
            accumulated_records=500,
            new_records=500
        )

        self.assertEqual(
            result["decision"], "SKIP_TRAINING"
        )

    def test_no_trigger(self):

        result = self.evaluate()

        self.assertEqual(
            result["decision"], "SKIP_TRAINING"
        )

    def test_data_growth(self):

        result = self.evaluate(
            accumulated_records=90000,
            new_records=16216
        )

        self.assertEqual(
            result["decision"], "TRAIN"
        )

    def test_data_drift(self):

        result = self.evaluate(
            drift_report={
                "drift_detected": True,
                "significant_drift_columns": [
                    "house_size"
                ]
            }
        )

        self.assertEqual(
            result["decision"], "TRAIN"
        )

    def test_new_categories(self):

        result = self.evaluate(
            category_report={
                "new_category_ratio": 0.08
            }
        )

        self.assertEqual(
            result["decision"], "TRAIN"
        )

    def test_mae_degradation(self):

        result = self.evaluate(
            performance_report={
                "mae_degradation": 0.15
            }
        )

        self.assertEqual(
            result["decision"], "TRAIN"
        )

    def test_insufficient_recent_records(self):

        result = self.evaluate(
            new_records=50
        )

        self.assertEqual(
            result["decision"], "SKIP_TRAINING"
        )

    def test_invalid_quality_ratio(self):

        with self.assertRaises(ValueError):

            self.evaluate(
                quality_report={
                    "valid_ratio": float("nan")
                }
            )


if __name__ == "__main__":
    unittest.main()
