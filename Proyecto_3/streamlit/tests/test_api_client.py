import unittest

from unittest.mock import Mock, patch

import requests

from src import api_client


class APIClientTests(unittest.TestCase):

    @patch("src.api_client.requests.request")
    def test_model_info(self, request):

        response = Mock()

        response.ok = True

        response.json.return_value = {
            "version": "2"
        }

        request.return_value = response

        result = api_client.model_info()

        self.assertEqual(
            result["version"], "2"
        )

    @patch("src.api_client.requests.request")
    def test_prediction(self, request):

        response = Mock()

        response.ok = True

        response.json.return_value = {
            "prediction": 266277.54,
            "model_version": "2"
        }

        request.return_value = response

        payload = {"bed": 3}

        result = api_client.predict(payload)

        self.assertEqual(
            result["model_version"], "2"
        )

        self.assertEqual(
            request.call_args.kwargs["json"],
            payload
        )

    @patch("src.api_client.requests.request")
    def test_http_error(self, request):

        response = Mock()

        response.ok = False

        response.status_code = 422

        response.json.return_value = {
            "detail": "Invalid input"
        }

        request.return_value = response

        with self.assertRaisesRegex(
            api_client.APIError,
            "HTTP 422"
        ):

            api_client.predict({})

    @patch("src.api_client.requests.request")
    def test_connection_error(self, request):

        request.side_effect = (
            requests.ConnectionError()
        )

        with self.assertRaises(
            api_client.APIError
        ):

            api_client.model_info()


if __name__ == "__main__":

    unittest.main()
