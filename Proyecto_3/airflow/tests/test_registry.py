import unittest

from src.registry import evaluate_promotion


POLICY = {
    "promotion": {
        "minimum_mae_improvement": 0.03,
        "maximum_rmse_degradation": 0.01
    }
}

REFERENCE = {
    "mae": 50000,
    "rmse": 65000
}


class PromotionTests(unittest.TestCase):

    def test_approved_candidate(self):

        result = evaluate_promotion(
            {"mae": 45000, "rmse": 60000},
            REFERENCE,
            POLICY
        )

        self.assertTrue(result["approved"])

    def test_insufficient_mae_improvement(self):

        result = evaluate_promotion(
            {"mae": 49500, "rmse": 60000},
            REFERENCE,
            POLICY
        )

        self.assertFalse(result["approved"])

    def test_rmse_degradation(self):

        result = evaluate_promotion(
            {"mae": 45000, "rmse": 67000},
            REFERENCE,
            POLICY
        )

        self.assertFalse(result["approved"])

    def test_threshold_boundary(self):

        result = evaluate_promotion(
            {"mae": 48500, "rmse": 65650},
            REFERENCE,
            POLICY
        )

        self.assertTrue(result["approved"])

    def test_invalid_reference(self):

        with self.assertRaises(ValueError):

            evaluate_promotion(
                {"mae": 100, "rmse": 200},
                {"mae": 0, "rmse": 300},
                POLICY
            )

    def test_nonfinite_metric(self):

        with self.assertRaises(ValueError):

            evaluate_promotion(
                {
                    "mae": float("nan"),
                    "rmse": 200
                },
                REFERENCE,
                POLICY
            )

    def test_real_group8_candidate(self):

        result = evaluate_promotion(
            {
                "mae": 44163.69177579315,
                "rmse": 55759.74027503247
            },
            {
                "mae": 52404.241235995665,
                "rmse": 66847.37503309417
            },
            POLICY
        )

        self.assertTrue(result["approved"])

        self.assertAlmostEqual(
            result["mae_improvement"],
            0.15724966655069528
        )


if __name__ == "__main__":
    unittest.main()
