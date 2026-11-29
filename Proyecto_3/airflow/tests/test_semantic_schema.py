import unittest

from src.semantic_schema import inspect_observed_types


class SemanticSchemaTests(unittest.TestCase):

    def test_compatible_numeric_types(self):

        result = inspect_observed_types({
            "price": [
                "float",
                "int",
                "str",
                "NoneType"
            ]
        })

        self.assertTrue(result["compatible"])

    def test_numeric_object_rejected(self):

        result = inspect_observed_types({
            "price": ["float", "dict"]
        })

        self.assertFalse(result["compatible"])

        self.assertEqual(
            result["incompatible_types"]["price"],
            ["dict"]
        )

    def test_boolean_rejected(self):

        result = inspect_observed_types({
            "bed": ["bool"]
        })

        self.assertFalse(result["compatible"])

    def test_categorical_list_rejected(self):

        result = inspect_observed_types({
            "city": ["str", "list"]
        })

        self.assertFalse(result["compatible"])

    def test_missing_predictor_allowed(self):

        result = inspect_observed_types({
            "bed": ["float", "NoneType"]
        })

        self.assertTrue(result["compatible"])

    def test_numeric_identifier_allowed(self):

        result = inspect_observed_types({
            "zip_code": ["float", "int", "str"]
        })

        self.assertTrue(result["compatible"])


if __name__ == "__main__":
    unittest.main()
