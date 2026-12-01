import tempfile
import unittest

from pathlib import Path
from mlflow import MlflowClient


class RegistryTests(unittest.TestCase):

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()

        database = (
            Path(self.directory.name) / "test.db"
        )

        self.client = MlflowClient(
            tracking_uri=f"sqlite:///{database}"
        )

        self.name = "controlled-ci-model"

        self.client.create_registered_model(
            self.name
        )

    def tearDown(self):
        self.directory.cleanup()

    def create_version(self):
        return self.client.create_model_version(
            name=self.name,
            source="file:///tmp/controlled-model"
        )

    def test_registered_model(self):
        model = self.client.get_registered_model(
            self.name
        )

        self.assertEqual(model.name, self.name)

    def test_model_version(self):
        model = self.create_version()

        self.assertEqual(model.version, "1")

    def test_champion_alias(self):
        model = self.create_version()

        self.client.set_registered_model_alias(
            self.name,
            "champion",
            model.version
        )

        champion = (
            self.client.get_model_version_by_alias(
                self.name,
                "champion"
            )
        )

        self.assertEqual(
            champion.version,
            model.version
        )

    def test_rejected_candidate_preserves_alias(self):

        champion = self.create_version()
        candidate = self.create_version()

        self.client.set_registered_model_alias(
            self.name,
            "champion",
            champion.version
        )

        self.client.set_model_version_tag(
            self.name,
            candidate.version,
            "promotion_decision",
            "REJECT"
        )

        active = (
            self.client.get_model_version_by_alias(
                self.name,
                "champion"
            )
        )

        self.assertEqual(
            active.version,
            champion.version
        )

        rejected = self.client.get_model_version(
            self.name,
            candidate.version
        )

        self.assertEqual(
            rejected.tags["promotion_decision"],
            "REJECT"
        )


if __name__ == "__main__":
    unittest.main()
