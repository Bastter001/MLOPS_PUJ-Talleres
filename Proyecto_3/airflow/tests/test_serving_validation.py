import unittest

from unittest.mock import Mock

import numpy as np

from src.serving_validation import (
    validate_registered_model
)


class ServingValidationTests(unittest.TestCase):

    def validate(self, predictions):

        model = Mock()

        model.predict.return_value = np.array(
            predictions,
            dtype=float
        )

        loader = Mock(return_value=model)

        report = validate_registered_model(
            "proyecto3-real-estate-price",
            "2",
            loader=loader
        )

        loader.assert_called_once_with(
            "models:/proyecto3-real-estate-price/2"
        )

        return report

    def test_valid_predictions(self):

        report = self.validate([
            250000,
            270000
        ])

        self.assertEqual(
            report["status"],
            "PASS"
        )

    def test_nonfinite_predictions(self):

        with self.assertRaises(RuntimeError):

            self.validate([
                250000,
                float("nan")
            ])

    def test_negative_prediction(self):

        with self.assertRaises(RuntimeError):

            self.validate([
                250000,
                -100
            ])

    def test_unexpected_shape(self):

        with self.assertRaises(RuntimeError):

            self.validate([
                250000
            ])


if __name__ == "__main__":
    unittest.main()
