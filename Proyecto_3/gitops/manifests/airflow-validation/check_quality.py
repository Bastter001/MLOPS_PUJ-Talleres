import os
import json
import hashlib

from src.database import get_connection
from src.quality import prepare_records
from src.preprocessing import process_stored_batch

RUN_ID = "grupo8_initial_ingestion_20261128T173417Z"

assert os.environ["GIT_COMMIT"] == os.environ["EXPECTED_GIT_SHA"]

print("IMAGE_METADATA: OK")

with get_connection() as conn:
    with conn.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")

        cur.execute("""
            SELECT batch_id, source_group,
                   raw_payload, payload_sha256
            FROM raw_data.batches
            WHERE dag_run_id = %s
        """, (RUN_ID,))

        result = cur.fetchone()

        assert result is not None

        cur.execute("""
            SELECT COUNT(*)
            FROM clean_data.properties
        """)

        clean_before = cur.fetchone()[0]

batch_id, group, payload, expected_hash = result

payload = bytes(payload)

assert group == 8

assert hashlib.sha256(payload).hexdigest() == expected_hash

document = json.loads(payload)

assert int(document["group_number"]) == 8
assert document["batch_number"] == 0
assert len(document["data"]) == 73784

print("RAW_INTEGRITY: OK")

rows, report = prepare_records(document["data"])

assert len(rows) == report["records_valid"]

assert (
    report["records_valid"]
    + report["records_rejected"]
    + report["duplicate_rows"]
    == report["records_received"]
)

assert all(row["price"] > 0 for row in rows)

assert len({row["row_hash"] for row in rows}) == len(rows)

print("ROW_NORMALIZATION: OK")

print(json.dumps(
    report,
    indent=2,
    allow_nan=False
))

with get_connection() as conn:
    with conn.cursor() as cur:

        cur.execute("SET TRANSACTION READ ONLY")

        cur.execute("""
            SELECT COUNT(*)
            FROM clean_data.properties
        """)

        clean_after = cur.fetchone()[0]

assert clean_before == clean_after

print("CLEAN_BEFORE:", clean_before)
print("CLEAN_AFTER:", clean_after)
print("DATABASE_UNCHANGED: OK")

print("QUALITY_INTEGRATION: SUCCESS")
