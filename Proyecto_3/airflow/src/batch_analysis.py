import hashlib
import json

from src.database import get_connection
from src.quality import prepare_records
from src.audit import save_validation, update_run


def inspect_batch_quality(batch_id, dag_run_id):

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute("""
                SELECT raw_payload,
                       payload_sha256,
                       source_group
                FROM raw_data.batches
                WHERE batch_id = %s
            """, (batch_id,))

            result = cur.fetchone()

    if result is None:
        raise RuntimeError("RAW batch not found")

    payload, expected_hash, group = result

    payload = bytes(payload)

    if group != 8:
        raise RuntimeError("Unexpected source group")

    if hashlib.sha256(
        payload
    ).hexdigest() != expected_hash:

        raise RuntimeError("RAW integrity failure")

    document = json.loads(payload)

    if document["group_number"] != 8:
        raise RuntimeError("Invalid payload group")

    records, report = prepare_records(
        document["data"]
    )

    report["batch_id"] = batch_id

    report["source_batch_number"] = document[
        "batch_number"
    ]

    report["sha256_verified"] = True

    status = (
        "PASS"
        if report["training_quality_gate"]
        else "FAIL"
    )

    save_validation(
        dag_run_id,
        batch_id,
        "DATA_QUALITY_INSPECTION",
        status,
        report
    )

    update_run(
        dag_run_id,
        records_received=report["records_received"],
        records_valid=report["records_valid"],
        records_rejected=report["records_rejected"],
        quality_report=report
    )

    return report
