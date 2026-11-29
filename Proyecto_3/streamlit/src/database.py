from contextlib import contextmanager

import pandas as pd
import psycopg2

from psycopg2.extras import RealDictCursor

from src import settings


@contextmanager
def connection():

    if not settings.DB_PASSWORD:

        raise RuntimeError(
            "Database credentials not configured"
        )

    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        dbname=settings.DB_NAME,
        user=settings.DB_USER,
        password=settings.DB_PASSWORD,
        connect_timeout=5,
        application_name="proyecto3-streamlit",
        options="-c statement_timeout=10000"
    )

    try:

        conn.set_session(
            readonly=True,
            autocommit=True
        )

        yield conn

    finally:

        conn.close()


def query(sql, params=None):

    with connection() as conn:

        with conn.cursor(
            cursor_factory=RealDictCursor
        ) as cur:

            cur.execute(
                sql,
                params or ()
            )

            rows = cur.fetchall()

            columns = [
                item.name
                for item in cur.description
            ]

    return pd.DataFrame(
        [dict(row) for row in rows],
        columns=columns
    )


def training_history():

    return query("""
        SELECT
            dag_run_id,
            batch_id,
            execution_date,
            records_received,
            records_valid,
            records_rejected,
            accumulated_records,
            training_decision,
            training_reason,
            candidate_version,
            production_version,
            promotion_decision,
            promotion_reason,
            candidate_metrics,
            production_metrics,
            performance_change,
            quality_report,
            new_categories,
            drift_report,
            mlflow_run_id,
            final_status,
            error_message,
            finished_at
        FROM audit.training_history
        ORDER BY execution_date DESC
        LIMIT 200
    """)


def validation_reports(dag_run_id):

    return query("""
        SELECT
            validation_type,
            validation_status,
            details,
            created_at
        FROM audit.validation_reports
        WHERE dag_run_id = %s
        ORDER BY report_id
    """, (dag_run_id,))


def inference_summary():

    return query("""
        SELECT
            COALESCE(
                model_version,
                'Not assigned'
            ) AS model_version,
            status,
            COUNT(*) AS requests,
            AVG(latency_ms) AS average_latency_ms
        FROM raw_data.inference_events
        GROUP BY model_version, status
        ORDER BY model_version, status
    """)


def inference_history(limit=200):

    limit = min(
        max(int(limit), 1),
        1000
    )

    return query("""
        SELECT
            inference_id::text AS inference_id,
            created_at,
            input_data,
            prediction,
            model_name,
            model_version,
            mlflow_run_id,
            status,
            latency_ms,
            error_message
        FROM raw_data.inference_events
        ORDER BY created_at DESC
        LIMIT %s
    """, (limit,))


def inference_latency():

    return query("""
        SELECT
            model_version,
            COUNT(*) AS requests,
            AVG(latency_ms) AS mean_ms,
            percentile_cont(0.50)
                WITHIN GROUP (
                    ORDER BY latency_ms
                ) AS p50_ms,
            percentile_cont(0.95)
                WITHIN GROUP (
                    ORDER BY latency_ms
                ) AS p95_ms,
            percentile_cont(0.99)
                WITHIN GROUP (
                    ORDER BY latency_ms
                ) AS p99_ms
        FROM raw_data.inference_events
        WHERE status = 'SUCCESS'
          AND latency_ms IS NOT NULL
        GROUP BY model_version
        ORDER BY model_version
    """)
