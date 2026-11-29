import unittest

from contextlib import contextmanager

from unittest.mock import MagicMock, Mock, patch

from src.ingestion import fetch_and_preserve_batch


class IngestionRecoveryTests(unittest.TestCase):

    @contextmanager
    def database(self, responses):

        cursor = Mock()

        cursor.fetchone.side_effect = responses

        connection = MagicMock()

        connection.cursor.return_value.__enter__.return_value = (
            cursor
        )

        yield connection

    def execute(self, responses):

        with patch(
            "src.ingestion.settings.DATA_API_GROUP",
            8
        ), patch(
            "src.ingestion.get_connection",
            side_effect=lambda: self.database(
                responses
            )
        ), patch(
            "src.ingestion.requests.Session"
        ) as session:

            try:

                return fetch_and_preserve_batch(
                    "test-run"
                )

            finally:

                session.assert_not_called()

    def test_existing_raw_recovered(self):

        result = self.execute([
            ("g8-test", "RECEIVED")
        ])

        self.assertEqual(
            result["status"],
            "RECOVERED"
        )

    def test_http_error_not_recovered(self):

        with self.assertRaisesRegex(
            RuntimeError,
            "Stored batch contains an HTTP error"
        ):

            self.execute([
                ("g8-error", "HTTP_ERROR")
            ])

    def test_linked_duplicate_recovered(self):

        result = self.execute([
            None,
            (
                "g8-test",
                "previous-run",
                "CLEANED"
            )
        ])

        self.assertEqual(
            result["status"],
            "DUPLICATE"
        )

    def test_unresolved_execution_blocks_api(self):

        with self.assertRaisesRegex(
            RuntimeError,
            "Existe una solicitud pendiente"
        ):

            self.execute([
                None,
                None,
                (
                    "previous-run",
                    "FAILED"
                )
            ])


if __name__ == "__main__":
    unittest.main()
