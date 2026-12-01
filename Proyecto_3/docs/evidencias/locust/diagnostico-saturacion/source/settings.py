import os

MLFLOW_TRACKING_URI = os.getenv(
    "MLFLOW_TRACKING_URI",
    "http://mlflow:5000"
)

MODEL_NAME = os.getenv(
    "REGISTERED_MODEL_NAME",
    "proyecto3-real-estate-price"
)

MODEL_ALIAS = os.getenv(
    "MODEL_ALIAS",
    "champion"
)

MODEL_REFRESH_SECONDS = max(
    5,
    int(os.getenv(
        "MODEL_REFRESH_SECONDS",
        "30"
    ))
)

DB_HOST = os.getenv(
    "PROYECTO3_DB_HOST",
    "postgres"
)

DB_PORT = int(os.getenv(
    "PROYECTO3_DB_PORT",
    "5432"
))

DB_NAME = os.getenv(
    "PROYECTO3_DB_NAME",
    "proyecto3_data"
)

DB_USER = os.getenv(
    "PROYECTO3_DB_USER",
    "proyecto3_inference"
)

DB_PASSWORD = os.getenv(
    "PROYECTO3_DB_PASSWORD",
    ""
)

GIT_COMMIT = os.getenv(
    "GIT_COMMIT",
    "unknown"
)
