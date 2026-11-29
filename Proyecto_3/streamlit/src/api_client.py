import requests

from src import settings


class APIError(RuntimeError):

    pass


def request(method, path, payload=None):

    try:

        response = requests.request(
            method=method,
            url=settings.API_URL + path,
            json=payload,
            timeout=settings.API_TIMEOUT
        )

    except requests.RequestException as exc:

        raise APIError(
            "No fue posible conectar con FastAPI"
        ) from exc

    try:

        body = response.json()

    except ValueError as exc:

        raise APIError(
            "FastAPI devolvio una respuesta no JSON"
        ) from exc

    if not response.ok:

        raise APIError(
            f"HTTP {response.status_code}: {body}"
        )

    return body


def model_info():

    return request(
        "GET",
        "/model-info"
    )


def health():

    return request(
        "GET",
        "/health"
    )


def predict(features):

    return request(
        "POST",
        "/predict",
        features
    )
