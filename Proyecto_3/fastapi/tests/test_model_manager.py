import unittest

from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from src.model_manager import (
    ModelManager,
    ModelUnavailable
)


class FakeModel:

    def __init__(self, price):

        self.price = price

    def predict(self, frame):

        return np.full(
            len(frame),
            self.price,
            dtype=float
        )


def version(number):

    return SimpleNamespace(
        version=str(number),
        run_id=f"run-{number}",
        status="READY"
    )


class ModelManagerTests(unittest.TestCase):

    def setUp(self):

        self.client = Mock()

        self.client.get_model_version_by_alias.return_value = (
            version(1)
        )

        self.loader = Mock(
            return_value=FakeModel(250000)
        )

        self.manager = ModelManager(
            client=self.client,
            loader=self.loader
        )

    def test_initial_load(self):

        self.assertTrue(
            self.manager.refresh()
        )

        self.assertEqual(
            self.manager.snapshot().version,
            "1"
        )

    def test_no_model_available(self):

        with self.assertRaises(
            ModelUnavailable
        ):

            self.manager.predict({})

    def test_same_version_not_reloaded(self):

        self.manager.refresh()

        self.manager.refresh()

        self.assertEqual(
            self.loader.call_count,
            1
        )

    def test_dynamic_update(self):

        self.manager.refresh()

        self.client.get_model_version_by_alias.return_value = (
            version(2)
        )

        self.loader.return_value = (
            FakeModel(270000)
        )

        self.assertTrue(
            self.manager.refresh()
        )

        prediction, snapshot = (
            self.manager.predict({})
        )

        self.assertEqual(
            snapshot.version,
            "2"
        )

        self.assertEqual(
            prediction,
            270000
        )

    def test_failed_reload_keeps_previous(self):

        self.manager.refresh()

        self.client.get_model_version_by_alias.return_value = (
            version(2)
        )

        self.loader.side_effect = (
            RuntimeError("Download failed")
        )

        self.assertFalse(
            self.manager.refresh()
        )

        self.assertEqual(
            self.manager.snapshot().version,
            "1"
        )

    def test_invalid_prediction_keeps_previous(self):

        self.manager.refresh()

        self.client.get_model_version_by_alias.return_value = (
            version(2)
        )

        self.loader.return_value = (
            FakeModel(float("nan"))
        )

        self.assertFalse(
            self.manager.refresh()
        )

        self.assertEqual(
            self.manager.snapshot().version,
            "1"
        )

    def test_alias_changes_during_download(self):

        self.manager.refresh()

        self.client.get_model_version_by_alias.side_effect = [
            version(2),
            version(3)
        ]

        self.assertFalse(
            self.manager.refresh()
        )

        self.assertEqual(
            self.manager.snapshot().version,
            "1"
        )


if __name__ == "__main__":

    unittest.main()
