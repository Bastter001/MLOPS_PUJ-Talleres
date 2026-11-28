import hashlib
import json

from psycopg2.extras import execute_values

from src.database import get_connection
from src.quality import prepare_records, VERSION
from src.preprocessing import INSERT_SQL

BATCH_ID = (
    "g8-1b2085416295b2ea09906ced28f95b16bf"
    "1add6e9e3cdfe27ceaa895dd8658a9"
)

EXPECTED_RECORDS = 73784


class RollbackValidation(Exception):
    pass


try:

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute(
                "SELECT pg_advisory_xact_lock(83008)"
            )

            cur.execute("""
                SELECT raw_payload,
                       payload_sha256,
                       source_group
                FROM raw_data.batches
                WHERE batch_id = %s
            """, (BATCH_ID,))

            payload, expected_hash, group = cur.fetchone()

            payload = bytes(payload)

            assert group == 8

            assert hashlib.sha256(
                payload
            ).hexdigest() == expected_hash

            document = json.loads(payload)

            assert int(document["group_number"]) == 8

            rows, report = prepare_records(
                document["data"]
            )

            assert len(rows) == EXPECTED_RECORDS

            cur.execute("""
                SELECT row_hash
                FROM clean_data.properties
                WHERE batch_id = %s
            """, (BATCH_ID,))

            stored_hashes = {
                row[0] for row in cur.fetchall()
            }

            expected_hashes = {
                row["row_hash"] for row in rows
            }

            assert stored_hashes == expected_hashes

            cur.execute("""
                SELECT COUNT(*)
                FROM clean_data.properties
            """)

            before = cur.fetchone()[0]

            assert before == EXPECTED_RECORDS

            values = [
                (
                    BATCH_ID,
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
                for row in rows
            ]

            inserted = execute_values(
                cur,
                INSERT_SQL,
                values,
                page_size=1000,
                fetch=True
            )

            cur.execute("""
                SELECT COUNT(*)
                FROM clean_data.properties
            """)

            after = cur.fetchone()[0]

            assert len(inserted) == 0

            assert before == after

            print(json.dumps({
                "batch_id": BATCH_ID,
                "records_before": before,
                "attempted_insertions": len(values),
                "inserted_records": len(inserted),
                "duplicate_conflicts": (
                    len(values) - len(inserted)
                ),
                "records_after": after,
                "hashes_match": True,
                "sha256_verified": True
            }, indent=2))

            raise RollbackValidation()

except RollbackValidation:
    print("VALIDATION_TRANSACTION: ROLLED_BACK")


with get_connection() as conn:
    with conn.cursor() as cur:

        cur.execute("""
            SELECT COUNT(*)
            FROM clean_data.properties
        """)

        assert cur.fetchone()[0] == EXPECTED_RECORDS

        cur.execute("""
            SELECT COUNT(*)
            FROM raw_data.batches
        """)

        assert cur.fetchone()[0] == 1

print("IDEMPOTENCY_VALIDATION: SUCCESS")
