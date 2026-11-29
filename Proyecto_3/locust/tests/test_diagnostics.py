import unittest

from src.diagnostics import classify_http_failure


class DiagnosticsTests(unittest.TestCase):

    def test_overload(self):
        self.assertEqual(
            classify_http_failure(429),
            "HTTP 429"
        )

    def test_service_unavailable(self):
        self.assertEqual(
            classify_http_failure(503),
            "HTTP 503"
        )

    def test_server_error(self):
        self.assertEqual(
            classify_http_failure(500),
            "HTTP 500"
        )

    def test_transport_timeout(self):
        self.assertEqual(
            classify_http_failure(
                0, TimeoutError("Timed out")
            ),
            "TRANSPORT_TIMEOUT"
        )

    def test_transport_connection(self):
        self.assertEqual(
            classify_http_failure(
                0, ConnectionError("Connection refused")
            ),
            "TRANSPORT_CONNECTION"
        )

    def test_transport_unknown(self):
        self.assertEqual(
            classify_http_failure(0),
            "TRANSPORT_OTHER"
        )


if __name__ == "__main__":
    unittest.main()
