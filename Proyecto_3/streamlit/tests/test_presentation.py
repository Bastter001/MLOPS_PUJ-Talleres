import unittest

from src.presentation import (
    as_object,
    number,
    percentage,
    reason_labels
)


class PresentationTests(unittest.TestCase):

    def test_json_conversion(self):

        self.assertEqual(
            as_object('{"decision":"TRAIN"}'),
            {"decision": "TRAIN"}
        )

    def test_invalid_json(self):

        self.assertEqual(
            as_object("invalid"),
            {}
        )

    def test_number_format(self):

        self.assertEqual(
            number(168335),
            "168.335"
        )

    def test_percentage(self):

        self.assertEqual(
            percentage(0.0902),
            "9,02%"
        )

    def test_missing_number(self):

        self.assertEqual(
            number(None),
            "N/D"
        )

    def test_reason_translation(self):

        self.assertEqual(
            reason_labels([
                {"code": "DATA_GROWTH"}
            ]),
            [
                "Crecimiento del volumen de datos"
            ]
        )


if __name__ == "__main__":

    unittest.main()
