import os
import json

from src.database import get_connection
from src.preprocessing import process_stored_batch

BATCH_ID = (
    "g8-1b2085416295b2ea09906ced28f95b16bf"
    "1add6e9e3cdfe27ceaa895dd8658a9"
)

RUN_ID = "grupo8_initial_ingestion_20261128T173417Z"

EXPECTED_RECORDS = 73784

assert os.environ["GIT_COMMIT"] == os.environ["EXPECTED_GIT_SHA"]

def database_state():

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute("""
                SELECT COUNT(*)
                FROM raw_data.batches
            """)
            raw_count = cur.fetchone()[0]

            cur.execute("""
                SELECT COUNT(*)
                FROM clean_data.properties
                WHERE batch_id = %s
            """, (BATCH_ID,))
            clean_count = cur.fetchone()[0]

    return raw_count, clean_count

raw_before, clean_before = database_state()

assert raw_before == 1

assert clean_before in (0, EXPECTED_RECORDS)

print("RAW_BATCHES_BEFORE:", raw_before)
print("CLEAN_BEFORE:", clean_before)

report = process_stored_batch(
    batch_id=BATCH_ID,
    dag_run_id=RUN_ID
)

print("===== PROCESSING REPORT =====")

print(json.dumps(
    report,
    indent=2,
    allow_nan=False,
    default=str
))

assert report["records_received"] == EXPECTED_RECORDS
assert report["records_valid"] == EXPECTED_RECORDS
assert report["training_quality_gate"] is True

raw_after, clean_after = database_state()

assert raw_after == raw_before
assert clean_after == EXPECTED_RECORDS

assert report["inserted_this_run"] == (
    EXPECTED_RECORDS - clean_before
)

print("RAW_BATCHES_AFTER:", raw_after)
print("CLEAN_AFTER:", clean_after)
print("RAW_TO_CLEAN: SUCCESS")
