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


# Concurrency and database configuration

MAX_CONCURRENT_INFERENCES = int(
    os.getenv("MAX_CONCURRENT_INFERENCES", "4")
)

INFERENCE_QUEUE_TIMEOUT = float(
    os.getenv("INFERENCE_QUEUE_TIMEOUT", "1.0")
)

DB_POOL_MIN = int(
    os.getenv("DB_POOL_MIN", "2")
)

DB_POOL_MAX = int(
    os.getenv("DB_POOL_MAX", "10")
)

DB_POOL_WAIT_SECONDS = float(
    os.getenv("DB_POOL_WAIT_SECONDS", "2.0")
)

MODEL_INFERENCE_N_JOBS = int(
    os.getenv("MODEL_INFERENCE_N_JOBS", "1")
)

if not 1 <= DB_POOL_MIN <= DB_POOL_MAX:
    raise ValueError("Invalid database pool configuration")

if not 1 <= MAX_CONCURRENT_INFERENCES <= DB_POOL_MAX - 2:
    raise ValueError("Invalid inference concurrency")

if DB_POOL_WAIT_SECONDS <= 0:
    raise ValueError("Invalid database pool timeout")

if INFERENCE_QUEUE_TIMEOUT <= 0:
    raise ValueError("Invalid inference admission timeout")

if MODEL_INFERENCE_N_JOBS < 1:
    raise ValueError("Invalid model parallelism")
