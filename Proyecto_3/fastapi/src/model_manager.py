import logging

from dataclasses import dataclass
from threading import Lock, Event, Thread

import mlflow
import mlflow.sklearn
import numpy as np
import pandas as pd

from mlflow.tracking import MlflowClient

from src import settings

from src.metrics import (
    MODEL_READY,
    MODEL_INFO,
    MODEL_RELOADS
)


logger = logging.getLogger(__name__)


class ModelUnavailable(Exception):
    pass


@dataclass(frozen=True)
class ModelSnapshot:

    model: object
    version: str
    run_id: str | None


class ModelManager:

    def __init__(
        self,
        client=None,
        loader=None
    ):

        mlflow.set_tracking_uri(
            settings.MLFLOW_TRACKING_URI
        )

        self.client = (
            client
            if client is not None
            else MlflowClient()
        )

        self.loader = (
            loader
            if loader is not None
            else mlflow.sklearn.load_model
        )

        self._snapshot = None

        self._lock = Lock()

        self._refresh_lock = Lock()

        self._stop = Event()

        self._thread = None

    def snapshot(self):

        with self._lock:

            return self._snapshot

    def ready(self):

        return self.snapshot() is not None

    def refresh(self):

        with self._refresh_lock:

            return self._refresh()

    def _refresh(self):

        try:

            target = (
                self.client
                .get_model_version_by_alias(
                    settings.MODEL_NAME,
                    settings.MODEL_ALIAS
                )
            )

            if target.status != "READY":

                raise RuntimeError(
                    "Target model is not READY"
                )

            version = str(target.version)

            previous = self.snapshot()

            if (
                previous is not None
                and previous.version == version
            ):

                return False

            uri = (
                f"models:/{settings.MODEL_NAME}/"
                f"{version}"
            )

            logger.info(
                "Downloading model version %s",
                version
            )

            candidate = self.loader(uri)

            self.configure_inference(candidate)
            self.validate_model(candidate)

            latest = (
                self.client
                .get_model_version_by_alias(
                    settings.MODEL_NAME,
                    settings.MODEL_ALIAS
                )
            )

            if str(latest.version) != version:

                MODEL_RELOADS.labels(
                    status="stale"
                ).inc()

                return False

            if latest.status != "READY":

                raise RuntimeError(
                    "Target model is no longer READY"
                )

            snapshot = ModelSnapshot(
                model=candidate,
                version=version,
                run_id=target.run_id
            )

            with self._lock:

                self._snapshot = snapshot

                MODEL_INFO.info({
                    "model_name": settings.MODEL_NAME,
                    "model_version": version,
                    "run_id": target.run_id or ""
                })

                MODEL_READY.set(1)

            MODEL_RELOADS.labels(
                status="success"
            ).inc()

            logger.info(
                "MODEL_ACTIVATED: %s",
                version
            )

            return True

        except Exception:

            MODEL_RELOADS.labels(
                status="error"
            ).inc()

            logger.exception(
                "Model refresh failed; "
                "previous model retained"
            )

            if not self.ready():

                MODEL_READY.set(0)

            return False

    @staticmethod
    def configure_inference(model):

        if not hasattr(model, "get_params"):
            return

        parameters = model.get_params(deep=True)

        updates = {
            name: settings.MODEL_INFERENCE_N_JOBS
            for name in parameters
            if name == "n_jobs"
            or name.endswith("__n_jobs")
        }

        if updates:
            model.set_params(**updates)

            logger.info(
                "Inference parallelism configured: %s",
                updates
            )

    @staticmethod
    def validate_model(model):

        sample = pd.DataFrame([{
            "bed": 3.0,
            "bath": 2.0,
            "acre_lot": 0.23,
            "house_size": 1837.0,
            "state": "Texas",
            "city": "Houston",
            "zip_code": "77001"
        }])

        values = np.asarray(
            model.predict(sample)
        )

        if values.shape != (1,):

            raise ValueError(
                "Unexpected prediction shape"
            )

        if not np.isfinite(values).all():

            raise ValueError(
                "Non-finite model output"
            )

        if (values <= 0).any():

            raise ValueError(
                "Invalid predicted price"
            )

    def predict(self, input_data):

        snapshot = self.snapshot()

        if snapshot is None:

            raise ModelUnavailable(
                "No production model loaded"
            )

        frame = pd.DataFrame([
            input_data
        ])

        values = np.asarray(
            snapshot.model.predict(frame)
        )

        if values.shape != (1,):

            raise ValueError(
                "Unexpected prediction shape"
            )

        prediction = float(values[0])

        if (
            not np.isfinite(prediction)
            or prediction <= 0
        ):

            raise ValueError(
                "Invalid model prediction"
            )

        return prediction, snapshot

    def _polling_loop(self):

        while not self._stop.is_set():

            self.refresh()

            self._stop.wait(
                settings.MODEL_REFRESH_SECONDS
            )

    def start(self):

        if (
            self._thread is not None
            and self._thread.is_alive()
        ):

            return

        self._stop.clear()

        self._thread = Thread(
            target=self._polling_loop,
            daemon=True,
            name="model-refresh"
        )

        self._thread.start()

    def stop(self):

        self._stop.set()

        if self._thread is not None:

            self._thread.join(
                timeout=5
            )
