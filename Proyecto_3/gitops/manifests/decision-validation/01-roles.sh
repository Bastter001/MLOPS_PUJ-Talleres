#!/bin/bash
set -euo pipefail

psql -v ON_ERROR_STOP=1 \
    --username "$POSTGRES_USER" \
    --dbname "$POSTGRES_DB" \
    -v training_password="$VALIDATION_TRAINING_PASSWORD" <<'SQL'

CREATE ROLE proyecto3_owner NOLOGIN;

CREATE ROLE proyecto3_training
LOGIN PASSWORD :'training_password';

CREATE ROLE proyecto3_inference NOLOGIN;

CREATE ROLE proyecto3_reader NOLOGIN;

GRANT CREATE, CONNECT
ON DATABASE proyecto3_validation
TO proyecto3_owner;

GRANT CONNECT
ON DATABASE proyecto3_validation
TO proyecto3_training;

SQL
