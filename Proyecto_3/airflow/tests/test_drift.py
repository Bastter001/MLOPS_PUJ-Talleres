import unittest

import pandas as pd
import numpy as np

from src.drift import (
    population_stability_index,
    categorical_drift,
    detect_new_categories,
    detect_data_drift
)


class DriftTests(unittest.TestCase):

    def test_identical_distributions(self):

        data = pd.Series(
            np.arange(100, dtype=float)
        )

        value = population_stability_index(
            data, data
        )

        self.assertAlmostEqual(
            value, 0, places=8
        )

    def test_shifted_distribution(self):

        reference = pd.Series(
            np.arange(100)
        )

        current = reference + 100

        value = population_stability_index(
            reference, current
        )

        self.assertGreater(
            value, 0.25
        )

    def test_constant_distribution_shift(self):

        reference = pd.Series(
            [1.0] * 100
        )

        current = pd.Series(
            [2.0] * 100
        )

        value = population_stability_index(
            reference, current
        )

        self.assertGreater(
            value, 0.25
        )

    def test_missing_numeric_values(self):

        value = population_stability_index(
            pd.Series([np.nan]),
            pd.Series([1.0])
        )

        self.assertIsNone(value)

    def test_categorical_identical(self):

        data = pd.Series(
            ["Texas", "Florida", "Texas"]
        )

        value = categorical_drift(
            data, data
        )

        self.assertAlmostEqual(
            value, 0
        )

    def test_categorical_shift(self):

        value = categorical_drift(
            pd.Series(["Texas"] * 100),
            pd.Series(["Florida"] * 100)
        )

        self.assertAlmostEqual(
            value, 1
        )

    def test_new_categories(self):

        reference = pd.DataFrame({
            "state": ["Texas", "Florida"]
        })

        current = pd.DataFrame({
            "state": [
                "Texas",
                "Florida",
                "California",
                "California"
            ]
        })

        result = detect_new_categories(
            reference,
            current,
            columns=["state"]
        )

        self.assertEqual(
            result["affected_records"], 2
        )

        self.assertAlmostEqual(
            result["new_category_ratio"], 0.5
        )

    def test_categories_not_double_counted(self):

        reference = pd.DataFrame({
            "state": ["Texas"],
            "city": ["Houston"]
        })

        current = pd.DataFrame({
            "state": ["California", "Texas"],
            "city": ["Los Angeles", "Houston"]
        })

        result = detect_new_categories(
            reference,
            current,
            columns=["state", "city"]
        )

        self.assertEqual(
            result["affected_records"], 1
        )


if __name__ == "__main__":
    unittest.main()
