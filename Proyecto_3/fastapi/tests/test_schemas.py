import unittest

from pydantic import ValidationError

from src.schemas import PropertyInput


def sample():

    return {
        "bed": 3,
        "bath": 2,
        "acre_lot": 0.23,
        "house_size": 1837,
        "state": "Texas",
        "city": "Houston",
        "zip_code": "77001"
    }


class SchemaTests(unittest.TestCase):

    def test_valid_property(self):

        item = PropertyInput(**sample())

        self.assertEqual(
            item.bed,
            3
        )

    def test_negative_bedrooms(self):

        data = sample()

        data["bed"] = -1

        with self.assertRaises(
            ValidationError
        ):

            PropertyInput(**data)

    def test_zero_house_size(self):

        data = sample()

        data["house_size"] = 0

        with self.assertRaises(
            ValidationError
        ):

            PropertyInput(**data)

    def test_zip_normalization(self):

        data = sample()

        data["zip_code"] = "02108"

        item = PropertyInput(**data)

        self.assertEqual(
            item.zip_code,
            "2108"
        )

    def test_unknown_field(self):

        data = sample()

        data["price"] = 250000

        with self.assertRaises(
            ValidationError
        ):

            PropertyInput(**data)

    def test_infinite_input(self):

        data = sample()

        data["acre_lot"] = float("inf")

        with self.assertRaises(
            ValidationError
        ):

            PropertyInput(**data)


if __name__ == "__main__":

    unittest.main()
