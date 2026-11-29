import unittest

import pandas as pd

from src.splitting import split_dataset

from src.incremental import (
    build_incremental_partitions
)


POLICY = {
    "model": {
        "random_state": 42
    },
    "evaluation": {
        "train_ratio": 0.70,
        "validation_ratio": 0.15,
        "test_ratio": 0.15
    },
    "data_quality": {
        "minimum_recent_records": 100
    }
}


def make_data(prefix, count):

    return pd.DataFrame([
        {
            "row_hash": f"{prefix}-{i:05d}",
            "batch_id": prefix,
            "price": 100000 + i
        }
        for i in range(count)
    ])


class IncrementalTests(unittest.TestCase):

    def setUp(self):

        self.historical = split_dataset(
            make_data("historical", 1000),
            POLICY
        )

        self.current = make_data(
            "recent",
            1000
        )

    def test_incremental_sizes(self):

        parts, report = (
            build_incremental_partitions(
                self.historical,
                self.current,
                POLICY
            )
        )

        self.assertEqual(
            len(parts["TRAIN"]), 1400
        )

        self.assertEqual(
            len(parts["VALIDATION"]), 150
        )

        self.assertEqual(
            len(parts["TEST"]), 150
        )

    def test_no_historical_test_leakage(self):

        parts, _ = build_incremental_partitions(
            self.historical,
            self.current,
            POLICY
        )

        original_test = set(
            self.historical["TEST"]["row_hash"]
        )

        new_train = set(
            parts["TRAIN"]["row_hash"]
        )

        self.assertFalse(
            original_test & new_train
        )

    def test_fresh_test_records(self):

        parts, _ = build_incremental_partitions(
            self.historical,
            self.current,
            POLICY
        )

        self.assertTrue(
            parts["TEST"]["batch_id"]
            .eq("recent")
            .all()
        )

    def test_historical_duplicates_excluded(self):

        duplicated = self.historical[
            "TRAIN"
        ].head(10)

        current = pd.concat([
            self.current,
            duplicated
        ], ignore_index=True)

        _, report = build_incremental_partitions(
            self.historical,
            current,
            POLICY
        )

        self.assertEqual(
            report["excluded_historical_duplicates"],
            10
        )

    def test_insufficient_recent_data(self):

        with self.assertRaises(RuntimeError):

            build_incremental_partitions(
                self.historical,
                self.current.head(50),
                POLICY
            )

    def test_no_novel_records(self):

        with self.assertRaises(RuntimeError):

            build_incremental_partitions(
                self.historical,
                self.historical["TRAIN"],
                POLICY
            )


if __name__ == "__main__":
    unittest.main()
