import uuid

from contextlib import contextmanager
from threading import Lock, BoundedSemaphore

from psycopg2.pool import ThreadedConnectionPool
from psycopg2.extras import Json

from src import settings


_pool = None
_pool_lock = Lock()

_pool_slots = BoundedSemaphore(
    settings.DB_POOL_MAX
)


class DatabasePoolTimeout(TimeoutError):
    pass



def get_pool():

    global _pool

    with _pool_lock:

        if _pool is None:

            _pool = ThreadedConnectionPool(
                minconn=settings.DB_POOL_MIN,
                maxconn=settings.DB_POOL_MAX,
                host=settings.DB_HOST,
                port=settings.DB_PORT,
                dbname=settings.DB_NAME,
                user=settings.DB_USER,
                password=settings.DB_PASSWORD,
                connect_timeout=5,
                options="-c statement_timeout=5000"
            )

    return _pool


@contextmanager
def connection():

    acquired = _pool_slots.acquire(
        timeout=settings.DB_POOL_WAIT_SECONDS
    )

    if not acquired:
        raise DatabasePoolTimeout(
            "Timed out waiting for database connection"
        )

    pool = None
    conn = None
    discard = False

    try:

        pool = get_pool()
        conn = pool.getconn()

        try:

            yield conn
            conn.commit()

        except Exception:

            try:
                if not conn.closed:
                    conn.rollback()
            except Exception:
                discard = True

            raise

    finally:

        try:

            if pool is not None and conn is not None:

                pool.putconn(
                    conn,
                    close=discard or bool(conn.closed)
                )

        finally:

            _pool_slots.release()


def check_database():

    with connection() as conn:

        with conn.cursor() as cur:

            cur.execute("SELECT 1")

            return cur.fetchone()[0] == 1


def save_inference(
    input_data,
    status,
    latency_ms,
    prediction=None,
    model_name=None,
    model_version=None,
    mlflow_run_id=None,
    error_message=None
):

    inference_id = str(uuid.uuid4())

    with connection() as conn:

        with conn.cursor() as cur:

            cur.execute("""
                INSERT INTO raw_data.inference_events (
                    inference_id,
                    input_data,
                    prediction,
                    model_name,
                    model_version,
                    mlflow_run_id,
                    status,
                    latency_ms,
                    error_message
                )
                VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s
                )
            """, (
                inference_id,
                Json(input_data),
                prediction,
                model_name,
                model_version,
                mlflow_run_id,
                status,
                latency_ms,
                error_message
            ))

    return inference_id


def close_pool():

    global _pool

    with _pool_lock:

        if _pool is not None:

            _pool.closeall()

            _pool = None
