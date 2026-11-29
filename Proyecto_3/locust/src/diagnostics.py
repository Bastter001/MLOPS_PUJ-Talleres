def classify_http_failure(status_code, error=None):

    if status_code == 0:

        error_name = type(error).__name__.lower()
        message = str(error).lower()

        if (
            "timeout" in error_name
            or "timed out" in message
            or "timeout" in message
        ):
            return "TRANSPORT_TIMEOUT"

        if (
            "connection" in error_name
            or "connection" in message
        ):
            return "TRANSPORT_CONNECTION"

        return "TRANSPORT_OTHER"

    return f"HTTP {status_code}"
