import os


API_URL = os.getenv(
    "INFERENCE_API_URL",
    "http://inference-api:8000"
).rstrip("/")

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
    "proyecto3_reader"
)

DB_PASSWORD = os.getenv(
    "PROYECTO3_DB_PASSWORD",
    ""
)

MLFLOW_UI_URL = os.getenv(
    "MLFLOW_UI_URL",
    "http://localhost:5000"
).rstrip("/")

GIT_COMMIT = os.getenv(
    "GIT_COMMIT",
    "development"
)

SOURCE_GROUP = 8

API_TIMEOUT = (5, 30)
