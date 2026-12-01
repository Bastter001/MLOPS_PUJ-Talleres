import hashlib
import json
import os
import time
import socket
import tempfile
import subprocess

from pathlib import Path
from importlib.metadata import version

import requests
import mlflow

from mlflow import MlflowClient


EXPECTED_SHA = (
    "acafd2c92f8c91746d2eb0428099f5e74c41bf70"
)

checks = {}


def reachable(host, port):

    try:
        with socket.create_connection(
            (host, port), timeout=3
        ):
            return True
    except OSError:
        return False


def validate_environment():

    checks["non_root_user"] = os.getuid() == 10001

    checks["mlflow_version"] = (
        version("mlflow") == "3.5.1"
    )

    checks["git_commit"] = (
        os.environ.get("GIT_COMMIT") == EXPECTED_SHA
    )

    targets = {
        "production_postgres": (
            "postgres.mlops.svc.cluster.local", 5432
        ),
        "production_mlflow": (
            "mlflow.mlops.svc.cluster.local", 5000
        ),
        "production_minio": (
            "minio.mlops.svc.cluster.local", 9000
        ),
        "production_data_api": (
            "data-api.mlops.svc.cluster.local", 80
        )
    }

    for name, (host, port) in targets.items():

        addresses = socket.getaddrinfo(
            host, port,
            type=socket.SOCK_STREAM
        )

        checks[name + "_blocked"] = (
            bool(addresses)
            and all(
                not reachable(address[4][0], port)
                for address in addresses
            )
        )

    assert all(checks.values()), checks

    print("ENVIRONMENT_VALIDATION: SUCCESS")


def wait_for_server(uri, process):

    for attempt in range(90):

        if process.poll() is not None:
            raise RuntimeError(
                "MLflow server exited unexpectedly"
            )

        try:
            response = requests.get(
                uri + "/health",
                timeout=2
            )

            if response.status_code == 200:
                return

        except requests.RequestException:
            pass

        time.sleep(2)

    raise RuntimeError(
        "MLflow server startup timeout"
    )


def validate_server():

    with tempfile.TemporaryDirectory() as tmp:

        workspace = Path(tmp)

        database = workspace / "mlflow.db"

        artifacts = workspace / "artifacts"

        artifacts.mkdir()

        uri = "http://127.0.0.1:5000"

        process = subprocess.Popen(
            [
                "mlflow", "server",
                "--host", "127.0.0.1",
                "--port", "5000",
                "--workers", "1",
                "--backend-store-uri",
                f"sqlite:///{database}",
                "--serve-artifacts",
                "--artifacts-destination",
                str(artifacts),
                "--allowed-hosts",
                "localhost,localhost:5000,"
                "127.0.0.1,127.0.0.1:5000"
            ],
            cwd=workspace
        )

        try:

            wait_for_server(uri, process)

            checks["http_health"] = True

            mlflow.set_tracking_uri(uri)

            mlflow.set_registry_uri(uri)

            assert mlflow.get_tracking_uri() == uri

            client = MlflowClient(
                tracking_uri=uri,
                registry_uri=uri
            )

            experiment_id = client.create_experiment(
                "mlflow-image-validation"
            )

            checks["experiment_created"] = bool(
                experiment_id
            )

            run = client.create_run(experiment_id)

            run_id = run.info.run_id

            client.log_param(
                run_id,
                "environment",
                "ISOLATED_VALIDATION"
            )

            client.log_metric(
                run_id,
                "validation_metric",
                1.0
            )

            checks["parameter_logged"] = (
                client.get_run(run_id)
                .data.params["environment"]
                == "ISOLATED_VALIDATION"
            )

            checks["metric_logged"] = (
                client.get_run(run_id)
                .data.metrics["validation_metric"]
                == 1.0
            )

            artifact = workspace / "validation.txt"

            artifact.write_text(
                "Proyecto 3 - MLflow CI/CD validation"
            )

            client.log_artifact(
                run_id,
                str(artifact)
            )

            download_dir = workspace / "downloads"
            download_dir.mkdir()

            downloaded = client.download_artifacts(
                run_id,
                "validation.txt",
                str(download_dir)
            )

            original_hash = hashlib.sha256(
                artifact.read_bytes()
            ).hexdigest()

            downloaded_hash = hashlib.sha256(
                Path(downloaded).read_bytes()
            ).hexdigest()

            checks["artifact_integrity"] = (
                original_hash == downloaded_hash
            )

            client.set_terminated(
                run_id,
                status="FINISHED"
            )

            checks["run_finished"] = (
                client.get_run(run_id).info.status
                == "FINISHED"
            )

            name = "mlflow-image-validation-model"

            client.create_registered_model(name)

            model_version = client.create_model_version(
                name=name,
                source=(
                    client.get_run(run_id)
                    .info.artifact_uri
                ),
                run_id=run_id
            )

            checks["model_version_created"] = (
                str(model_version.version) == "1"
            )

            client.set_registered_model_alias(
                name,
                "champion",
                model_version.version
            )

            active = client.get_model_version_by_alias(
                name,
                "champion"
            )

            checks["champion_alias"] = (
                str(active.version) == "1"
                and active.run_id == run_id
            )

            assert all(checks.values()), checks

            return {
                "checks": checks,
                "checks_passed": sum(checks.values()),
                "mlflow_version": version("mlflow"),
                "git_commit": EXPECTED_SHA,
                "artifact_sha256": original_hash,
                "run_id": run_id,
                "environment": "ISOLATED_VALIDATION",
                "integration_confirmed": True
            }

        finally:

            if process.poll() is None:

                process.terminate()

                try:
                    process.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


if __name__ == "__main__":

    validate_environment()

    result = validate_server()

    print("===== VALIDATION RESULTS =====")

    print(json.dumps(result, indent=2))

    print("MLFLOW_SERVER_INTEGRATION: SUCCESS")
