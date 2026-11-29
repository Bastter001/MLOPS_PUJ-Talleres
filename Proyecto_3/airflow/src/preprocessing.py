import hashlib
import json

from psycopg2.extras import execute_values, Json

from src.database import get_connection
from src.quality import prepare_records, VERSION


INSERT_SQL = """
    INSERT INTO clean_data.properties (
        batch_id,
        row_hash,
        brokered_by,
        status,
        price,
        bed,
        bath,
        acre_lot,
        street,
        city,
        state,
        zip_code,
        house_size,
        prev_sold_date,
        transformation_version
    )
    VALUES %s
    ON CONFLICT (row_hash) DO NOTHING
    RETURNING property_id
"""


def process_stored_batch(batch_id, dag_run_id):

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute(
                "SELECT pg_advisory_xact_lock(83008)"
            )

            cur.execute(
                """
                SELECT
                    source_group,
                    raw_payload,
                    payload_sha256
                FROM raw_data.batches
                WHERE batch_id = %s
                """,
                (batch_id,)
            )

            row = cur.fetchone()

            if row is None:
                raise ValueError("Batch not found")

            group, payload, expected_hash = row

            payload = bytes(payload)

            if group != 8:
                raise ValueError("Invalid source group")

            actual_hash = hashlib.sha256(
                payload
            ).hexdigest()

            if actual_hash != expected_hash:
                raise ValueError("RAW integrity failure")

            document = json.loads(payload)

            if int(document["group_number"]) != 8:
                raise ValueError("Invalid payload group")

            clean_rows, report = prepare_records(
                document["data"]
            )

            report["batch_id"] = batch_id
            report["source_batch_number"] = (
                document["batch_number"]
            )
            report["sha256_verified"] = True

            values = [
                (
                    batch_id,
                    row["row_hash"],
                    row["brokered_by"],
                    row["status"],
                    row["price"],
                    row["bed"],
                    row["bath"],
                    row["acre_lot"],
                    row["street"],
                    row["city"],
                    row["state"],
                    row["zip_code"],
                    row["house_size"],
                    row["prev_sold_date"],
                    VERSION
                )
                for row in clean_rows
            ]

            inserted = 0

            if values:
                result = execute_values(
                    cur,
                    INSERT_SQL,
                    values,
                    page_size=1000,
                    fetch=True
                )

                inserted = len(result)

            report["inserted_this_run"] = inserted

            report["existing_hash_conflicts"] = (
                len(values) - inserted
            )

            report["inserted_ratio"] = (
                inserted / report["records_received"]
            )

            report["existing_hash_conflict_ratio"] = (
                report["existing_hash_conflicts"]
                / report["records_received"]
            )

            cur.execute(
                """
                SELECT COUNT(*)
                FROM clean_data.properties
                WHERE batch_id = %s
                """,
                (batch_id,)
            )

            report["clean_records_for_batch"] = (
                cur.fetchone()[0]
            )

            cur.execute(
                "SELECT COUNT(*) FROM clean_data.properties"
            )

            report["accumulated_records"] = (
                cur.fetchone()[0]
            )

            quality_status = (
                "PASS"
                if report["training_quality_gate"]
                else "FAIL"
            )

            cur.execute(
                """
                UPDATE raw_data.batches
                SET
                    record_count = %s,
                    ingestion_status = %s,
                    processed_at = NOW()
                WHERE batch_id = %s
                """,
                (
                    report["records_received"],
                    "CLEANED",
                    batch_id
                )
            )

            cur.execute(
                """
                UPDATE audit.training_history
                SET
                    records_received = %s,
                    records_valid = %s,
                    records_rejected = %s,
                    accumulated_records = %s,
                    quality_report = %s
                WHERE dag_run_id = %s
                  AND batch_id = %s
                """,
                (
                    report["records_received"],
                    report["records_valid"],
                    report["records_rejected"],
                    report["accumulated_records"],
                    Json(report),
                    dag_run_id,
                    batch_id
                )
            )

            if cur.rowcount != 1:
                raise ValueError(
                    "Matching audit record not found"
                )

            cur.execute(
                """
                INSERT INTO audit.validation_reports (
                    dag_run_id,
                    batch_id,
                    validation_type,
                    validation_status,
                    details
                )
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (
                    dag_run_id,
                    batch_id,
                    validation_type
                )
                DO UPDATE SET
                    validation_status =
                        EXCLUDED.validation_status,
                    details = EXCLUDED.details
                """,
                (
                    dag_run_id,
                    batch_id,
                    "DATA_QUALITY",
                    quality_status,
                    Json(report)
                )
            )

    return report
