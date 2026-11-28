import unittest

import numpy as np
import pandas as pd

from src.features import (
    FEATURES,
    BASELINE_FEATURES,
    build_preprocessor
)

from src.training import (
    calculate_metrics,
    build_model
)

from src.splitting import (
    split_dataset,
    partition_hash
)


def policy():

    return {
        "model": {
            "algorithm": "RandomForestRegressor",
            "n_estimators": 5,
            "max_depth": 3,
            "min_samples_leaf": 1,
            "random_state": 42,
            "n_jobs": 1
        },
        "preprocessing": {
            "unknown_categories": "ignore",
            "minimum_category_frequency": 2,
            "maximum_categories": 10
        },
        "evaluation": {
            "train_ratio": 0.7,
            "validation_ratio": 0.15,
            "test_ratio": 0.15
        }
    }


def dataset():

    return pd.DataFrame([
        {
            "row_hash": f"row-{i:04d}",
            "batch_id": "g8-test",
            "bed": 2 + i % 4,
            "bath": 1 + i % 3,
            "acre_lot": 0.1 + i / 100,
            "house_size": 1000 + i * 20,
            "state": "Texas",
            "city": "Houston",
            "zip_code": "77001",
            "price": 100000 + i * 1000
        }
        for i in range(100)
    ])


class TrainingTests(unittest.TestCase):

    def test_partitions(self):

        parts = split_dataset(
            dataset(),
            policy()
        )

        self.assertEqual(
            len(parts["TRAIN"]), 70
        )

        self.assertEqual(
            len(parts["VALIDATION"]), 15
        )

        self.assertEqual(
            len(parts["TEST"]), 15
        )

    def test_reproducibility(self):

        first = split_dataset(
            dataset(),
            policy()
        )

        second = split_dataset(
            dataset().sample(
                frac=1,
                random_state=23
            ),
            policy()
        )

        for role in first:

            self.assertEqual(
                partition_hash(first[role]),
                partition_hash(second[role])
            )

    def test_unknown_categories(self):

        df = dataset()

        model = build_preprocessor(
            policy(),
            FEATURES
        )

        model.fit(df[FEATURES])

        sample = df[FEATURES].head(1).copy()

        sample["city"] = "Unknown city"

        transformed = model.transform(sample)

        self.assertTrue(
            np.isfinite(transformed).all()
        )

    def test_dummy(self):

        df = dataset()

        model = build_model(
            "dummy",
            BASELINE_FEATURES,
            policy()
        )

        model.fit(
            df[BASELINE_FEATURES],
            df["price"]
        )

        predictions = model.predict(
            df[BASELINE_FEATURES].head()
        )

        self.assertEqual(
            len(predictions), 5
        )

    def test_random_forest(self):

        df = dataset()

        model = build_model(
            "random_forest_b",
            FEATURES,
            policy()
        )

        model.fit(
            df[FEATURES],
            df["price"]
        )

        predictions = model.predict(
            df[FEATURES].head()
        )

        self.assertTrue(
            np.isfinite(predictions).all()
        )

    def test_metrics(self):

        result = calculate_metrics(
            [100, 200, 300],
            [100, 200, 300]
        )

        self.assertEqual(
            result["mae"], 0
        )

        self.assertEqual(
            result["rmse"], 0
        )

        self.assertEqual(
            result["r2"], 1
        )


if __name__ == "__main__":
    unittest.main()
