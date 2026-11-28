import unittest

from src.quality import (
    normalize_identifier,
    normalize_number,
    normalize_date,
    prepare_records
)


def sample_record():
    return {
        "brokered_by": 22611.0,
        "status": "for_sale",
        "price": 230000.0,
        "bed": 3.0,
        "bath": 2.0,
        "acre_lot": 0.23,
        "street": 657038.0,
        "city": "Houston",
        "state": "Texas",
        "zip_code": 77001.0,
        "house_size": 1837.0,
        "prev_sold_date": "2020-01-01"
    }


class QualityTests(unittest.TestCase):

    def test_identifier(self):
        self.assertEqual(
            normalize_identifier(22611.0),
            "22611"
        )

    def test_invalid_identifier(self):
        self.assertIsNone(
            normalize_identifier(3.14)
        )

    def test_negative_number(self):
        self.assertIsNone(
            normalize_number(-1)
        )

    def test_infinite_number(self):
        self.assertIsNone(
            normalize_number(float("inf"))
        )

    def test_invalid_date(self):
        self.assertIsNone(
            normalize_date("2026-02-30")
        )

    def test_valid_record(self):
        rows, report = prepare_records([
            sample_record()
        ])

        self.assertEqual(len(rows), 1)
        self.assertTrue(
            report["training_quality_gate"]
        )

    def test_invalid_price(self):
        record = sample_record()
        record["price"] = 0

        rows, report = prepare_records([
            record
        ])

        self.assertEqual(len(rows), 0)
        self.assertEqual(
            report["records_rejected"], 1
        )

    def test_duplicate_record(self):
        rows, report = prepare_records([
            sample_record(),
            sample_record()
        ])

        self.assertEqual(len(rows), 1)
        self.assertEqual(
            report["duplicate_rows"], 1
        )

    def test_schema_error(self):
        record = sample_record()
        del record["price"]

        with self.assertRaises(ValueError):
            prepare_records([record])

    def test_missing_predictor(self):
        record = sample_record()
        record["bed"] = -1

        rows, report = prepare_records([
            record
        ])

        self.assertIsNone(rows[0]["bed"])

    def test_normalized_duplicates(self):
        first = sample_record()
        second = sample_record()

        second["brokered_by"] = "22611"
        second["city"] = " Houston "

        rows, report = prepare_records([
            first, second
        ])

        self.assertEqual(len(rows), 1)


if __name__ == "__main__":
    unittest.main()
