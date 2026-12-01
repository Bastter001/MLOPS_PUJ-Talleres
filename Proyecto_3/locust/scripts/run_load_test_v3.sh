#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "$0")/../.."

USERS="${1:?Indicar usuarios}"
SPAWN_RATE="${2:?Indicar spawn rate}"
DURATION="${3:?Indicar duracion}"

CONFIG="${4:?Indicar archivo de configuracion}"

test -s "$CONFIG"

EXPECTED_VERSION=$(jq -er '.expected_model_version' "$CONFIG")

EXPECTED_RUN_ID=$(jq -er '.expected_mlflow_run_id' "$CONFIG")

EXPECTED_GIT_COMMIT=$(jq -er '.expected_fastapi_git_commit' "$CONFIG")

EVIDENCE_ROOT=$(jq -er '.evidence_root' "$CONFIG")

case "${USERS}:${SPAWN_RATE}:${DURATION}" in
    1:1:30s|10:2:3m|50:5:3m|100:10:3m)
        ;;
    *)
        echo "ERROR: escenario no autorizado"
        exit 1
        ;;
esac

SCENARIO="champion-${EXPECTED_VERSION}-users-${USERS}-$(date -u +%Y%m%dT%H%M%SZ)"

EVIDENCE_DIR="${EVIDENCE_ROOT}/${SCENARIO}"

K=(sudo /usr/local/bin/k3s kubectl)

sudo -v

exec 9>"$HOME/.proyecto3-locust.lock"

flock -n 9 || {
    echo "ERROR: otra prueba esta activa"
    exit 1
}

echo "===== PREFLIGHT ====="

PAUSED=$(
    "${K[@]}" exec -n mlops postgres-0 -- \
        psql -X -U mlops -d airflowdb -At -c "
            SELECT is_paused
            FROM dag
            WHERE dag_id = 'proyecto3_real_estate_mlops';
        "
)

if [[ "$PAUSED" != "t" ]]; then
    echo "ERROR: DAG inmobiliario no pausado"
    exit 1
fi

ACTIVE_RUNS=$(
    "${K[@]}" exec -n mlops postgres-0 -- \
        psql -X -U mlops -d airflowdb -At -c "
            SELECT COUNT(*)
            FROM dag_run
            WHERE state IN ('running', 'queued');
        "
)

if [[ "$ACTIVE_RUNS" != "0" ]]; then
    echo "ERROR: existen ejecuciones Airflow activas"
    exit 1
fi

"${K[@]}" rollout status deployment/locust \
    -n mlops --timeout=60s

"${K[@]}" rollout status deployment/inference-api \
    -n mlops --timeout=60s

"${K[@]}" exec -i -n mlops deployment/locust -- \
    python - "$EXPECTED_VERSION" "$EXPECTED_RUN_ID" "$EXPECTED_GIT_COMMIT" <<'PY'
import os
import sys
import requests

expected_version, expected_run_id, expected_git = sys.argv[1:]

assert os.environ["EXPECTED_MODEL_VERSION"] == expected_version

response = requests.get(
    "http://inference-api:8000/model-info",
    timeout=10
)

response.raise_for_status()

model = response.json()

assert str(model["version"]) == expected_version

assert model["git_commit"] == expected_git

assert model["mlflow_run_id"] == expected_run_id

print("CHAMPION_PREFLIGHT: SUCCESS")

response = requests.get(
    "http://localhost:8089/stats/requests",
    timeout=10
)

response.raise_for_status()

stats = response.json()

assert stats["user_count"] == 0

assert stats["state"] not in (
    "running", "spawning"
)


from pathlib import Path

for process in Path("/proc").iterdir():

    if not process.name.isdigit():
        continue

    try:
        arguments = (
            (process / "cmdline")
            .read_bytes()
            .split(bytes([0]))
        )

    except (OSError, PermissionError):
        continue

    if (
        b"--headless" in arguments
        and any(b"locust" in arg for arg in arguments)
    ):
        raise RuntimeError(
            "Another headless Locust process is active"
        )

print("LOCUST_HEADLESS_IDLE: SUCCESS")

print("LOCUST_IDLE: SUCCESS")
PY

# Bloqueo para evitar dos ejecuciones simultaneas
# de este script en la VM.



mkdir -p "$EVIDENCE_DIR"

cp "$CONFIG" "$EVIDENCE_DIR/benchmark-config.json"

printf '%s\n' "$EXPECTED_VERSION" \
    > "$EVIDENCE_DIR/expected-model-version.txt"

printf '%s\n' "$SCENARIO" \
    > "$EVIDENCE_ROOT/current-scenario.txt"

printf '%s\n' "$USERS" \
    > "$EVIDENCE_DIR/users.txt"

printf '%s\n' "$SPAWN_RATE" \
    > "$EVIDENCE_DIR/spawn-rate.txt"

printf '%s\n' "$DURATION" \
    > "$EVIDENCE_DIR/duration.txt"

capture_database() {

    "${K[@]}" exec -n mlops postgres-0 -- \
        psql -X -U mlops -d proyecto3_data --csv -c "
            SELECT
                model_version,
                status,
                COUNT(*) AS requests
            FROM raw_data.inference_events
            GROUP BY model_version, status
            ORDER BY model_version, status;
        "
}

capture_prometheus() {

    "${K[@]}" exec -i -n mlops airflow-scheduler-0 \
        -c scheduler -- python - \
        < locust/scripts/capture_metrics_v2.py
}

capture_fastapi() {

    "${K[@]}" get pods \
        -n mlops \
        -l app=inference-api \
        -o json \
    | jq '[
        .items[] |
        {
            name: .metadata.name,
            uid: .metadata.uid,
            created_at: .metadata.creationTimestamp,
            image: .spec.containers[0].image,
            container_id:
                .status.containerStatuses[0].containerID,
            restart_count:
                .status.containerStatuses[0].restartCount
        }
    ]'
}

echo "===== BASELINE ====="

capture_database \
    > "$EVIDENCE_DIR/database-before.csv"

capture_prometheus \
    > "$EVIDENCE_DIR/prometheus-before.json"

capture_fastapi \
    > "$EVIDENCE_DIR/fastapi-before.json"

"${K[@]}" top node \
    > "$EVIDENCE_DIR/node-before.txt"

"${K[@]}" top pods -n mlops \
    > "$EVIDENCE_DIR/pods-before.txt"

"${K[@]}" exec -n mlops deployment/locust -- \
    mkdir -p "/reports/${SCENARIO}"

echo "===== STARTING ${SCENARIO} ====="

date -u +%FT%TZ \
    > "$EVIDENCE_DIR/start-time.txt"

set +e

"${K[@]}" exec -n mlops deployment/locust -- \
    env LOCUST_FINAL_STATS_PATH="/reports/${SCENARIO}/final-stats.json" \
    locust \
        -f /app/locustfile.py \
        --headless \
        --host http://inference-api:8000 \
        --users "$USERS" \
        --spawn-rate "$SPAWN_RATE" \
        --run-time "$DURATION" \
        --stop-timeout 20 \
        --exit-code-on-error 1 \
        --csv "/reports/${SCENARIO}/results" \
        --csv-full-history \
        --html "/reports/${SCENARIO}/report.html" \
    2>&1 \
    | tee "$EVIDENCE_DIR/locust.log"

TEST_EXIT_CODE=${PIPESTATUS[0]}

set -e

printf '%s\n' "$TEST_EXIT_CODE" \
    > "$EVIDENCE_DIR/exit-code.txt"

date -u +%FT%TZ \
    > "$EVIDENCE_DIR/end-time.txt"

echo "LOCUST_EXIT_CODE: $TEST_EXIT_CODE"

echo "===== RETRIEVING REPORTS ====="

for FILE in \
    final-stats.json \
    results_stats.csv \
    results_stats_history.csv \
    results_failures.csv \
    results_exceptions.csv \
    report.html
do

    "${K[@]}" exec -n mlops deployment/locust -- \
        cat "/reports/${SCENARIO}/${FILE}" \
        > "$EVIDENCE_DIR/${FILE}" || {
            rm -f "$EVIDENCE_DIR/${FILE}"
            echo "MISSING_REPORT: ${FILE}" \
                | tee -a "$EVIDENCE_DIR/capture-errors.log"
        }

done

capture_evidence() {

    local filename="$1"
    shift

    if "$@" > "$EVIDENCE_DIR/${filename}.tmp"; then

        mv "$EVIDENCE_DIR/${filename}.tmp" \
            "$EVIDENCE_DIR/${filename}"

    else

        rm -f "$EVIDENCE_DIR/${filename}.tmp"

        echo "CAPTURE_FAILED: ${filename}" \
            | tee -a "$EVIDENCE_DIR/capture-errors.log"

    fi
}

echo "===== POST-TEST METRICS ====="

sleep 10

capture_evidence database-after.csv capture_database

capture_evidence prometheus-after.json capture_prometheus

capture_evidence fastapi-after.json capture_fastapi

capture_evidence node-after.txt "${K[@]}" top node

capture_evidence pods-after.txt "${K[@]}" top pods -n mlops


capture_range() {

    local start end

    start=$(cat "$EVIDENCE_DIR/start-time.txt")
    end=$(cat "$EVIDENCE_DIR/end-time.txt")

    "${K[@]}" exec -i -n mlops airflow-scheduler-0 \
        -c scheduler -- python - "$start" "$end" \
        < locust/scripts/capture_range_v2.py
}

echo "===== RANGE METRICS ====="

capture_evidence prometheus-range.json capture_range

echo "===== ANALYSIS ====="

python3 locust/scripts/analyze_results_v3.py \
    "$EVIDENCE_DIR"

echo "===== EVIDENCE DIRECTORY ====="

echo "$EVIDENCE_DIR"

ls -lh "$EVIDENCE_DIR"

if jq -e '.accepted == true' \
    "$EVIDENCE_DIR/summary.json" >/dev/null
then
    echo "SCENARIO_ACCEPTED: $SCENARIO"
else
    echo "SCENARIO_REQUIRES_REVIEW: $SCENARIO"
    exit 1
fi
