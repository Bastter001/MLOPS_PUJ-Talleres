import json
import logging
import time

from contextlib import asynccontextmanager

from fastapi import (
    FastAPI,
    HTTPException,
    Request,
    Response
)

from fastapi.exceptions import (
    RequestValidationError
)

from fastapi.responses import JSONResponse

from prometheus_client import (
    generate_latest,
    CONTENT_TYPE_LATEST
)

from starlette.concurrency import (
    run_in_threadpool
)

from src import settings

from src.database import (
    save_inference,
    check_database,
    close_pool
)

from src.schemas import (
    PropertyInput,
    PredictionOutput
)

from src.model_manager import (
    ModelManager,
    ModelUnavailable
)

from src.metrics import (
    INFERENCE_REQUESTS,
    INFERENCE_LATENCY,
    AUDIT_ERRORS
)


logging.basicConfig(
    level=logging.INFO
)

logger = logging.getLogger(__name__)

manager = ModelManager()


@asynccontextmanager
async def lifespan(app):

    manager.start()

    try:

        yield

    finally:

        manager.stop()

        close_pool()


app = FastAPI(
    title="Real Estate MLOps API",
    description=(
        "Servicio de inferencia inmobiliaria "
        "Proyecto Final MLOps Grupo 8"
    ),
    version="1.0.0",
    lifespan=lifespan
)


@app.middleware("http")
async def measure_inference(request, call_next):

    if (
        request.method != "POST"
        or request.url.path != "/predict"
    ):

        return await call_next(request)

    start = time.perf_counter()

    request.state.start_time = start

    status = 500

    try:

        response = await call_next(request)

        status = response.status_code

        return response

    finally:

        duration = (
            time.perf_counter() - start
        )

        INFERENCE_LATENCY.observe(duration)

        INFERENCE_REQUESTS.labels(
            status=str(status)
        ).inc()


@app.get("/health")
def health():

    return {
        "status": "ok",
        "service": "real-estate-inference",
        "group": 8,
        "git_commit": settings.GIT_COMMIT
    }


@app.get("/ready")
def ready():

    snapshot = manager.snapshot()

    if snapshot is None:

        raise HTTPException(
            status_code=503,
            detail="Model unavailable"
        )

    try:

        database_ready = check_database()

    except Exception:

        database_ready = False

    if not database_ready:

        raise HTTPException(
            status_code=503,
            detail="Audit database unavailable"
        )

    return {
        "status": "ready",
        "model_version": snapshot.version
    }


@app.get("/model-info")
def model_info():

    snapshot = manager.snapshot()

    if snapshot is None:

        raise HTTPException(
            status_code=503,
            detail="Model unavailable"
        )

    return {
        "model_name": settings.MODEL_NAME,
        "alias": settings.MODEL_ALIAS,
        "version": snapshot.version,
        "mlflow_run_id": snapshot.run_id,
        "refresh_interval_seconds":
            settings.MODEL_REFRESH_SECONDS,
        "git_commit": settings.GIT_COMMIT
    }


@app.get("/metrics", include_in_schema=False)
def metrics():

    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )


def elapsed_ms(request):

    start = getattr(
        request.state,
        "start_time",
        time.perf_counter()
    )

    return round(
        (time.perf_counter() - start) * 1000,
        3
    )


def audit_error(
    input_data,
    status,
    latency_ms,
    error_message,
    snapshot=None
):

    try:

        save_inference(
            input_data=input_data,
            status=status,
            latency_ms=latency_ms,
            model_name=settings.MODEL_NAME,
            model_version=(
                snapshot.version
                if snapshot else None
            ),
            mlflow_run_id=(
                snapshot.run_id
                if snapshot else None
            ),
            error_message=error_message
        )

        return True

    except Exception:

        AUDIT_ERRORS.inc()

        logger.exception(
            "Could not persist inference error"
        )

        return False


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request,
    exc
):

    if request.url.path == "/predict":

        raw_input = exc.body

        try:

            serialized = json.dumps(
                raw_input,
                allow_nan=False,
                default=str
            )

            input_data = json.loads(
                serialized
            )

        except Exception:

            input_data = {
                "unparsed_input":
                    str(raw_input)[:4000]
            }

        if not isinstance(
            input_data, dict
        ):

            input_data = {
                "submitted_data": input_data
            }

        persisted = await run_in_threadpool(
            audit_error,
            input_data,
            "VALIDATION_ERROR",
            elapsed_ms(request),
            "Request validation failed"
        )

        if not persisted:

            return JSONResponse(
                status_code=503,
                content={
                    "detail":
                        "Audit database unavailable"
                }
            )

    return JSONResponse(
        status_code=422,
        content={
            "detail": "Invalid request",
            "errors": [
                {
                    "location": error["loc"],
                    "message": error["msg"],
                    "type": error["type"]
                }
                for error in exc.errors()
            ]
        }
    )


@app.post(
    "/predict",
    response_model=PredictionOutput
)
def predict(
    payload: PropertyInput,
    request: Request
):

    data = payload.model_dump()

    snapshot = None

    try:

        prediction, snapshot = (
            manager.predict(data)
        )

    except ModelUnavailable:

        audit_error(
            data,
            "MODEL_UNAVAILABLE",
            elapsed_ms(request),
            "No model loaded"
        )

        raise HTTPException(
            status_code=503,
            detail="Model unavailable"
        )

    except Exception:

        logger.exception(
            "Inference failed"
        )

        persisted = audit_error(
            data,
            "INFERENCE_ERROR",
            elapsed_ms(request),
            "Prediction failed",
            snapshot=snapshot
        )

        raise HTTPException(
            status_code=500 if persisted else 503,
            detail=(
                "Inference failed"
                if persisted
                else "Audit database unavailable"
            )
        )

    latency = elapsed_ms(request)

    try:

        inference_id = save_inference(
            input_data=data,
            status="SUCCESS",
            latency_ms=latency,
            prediction=prediction,
            model_name=settings.MODEL_NAME,
            model_version=snapshot.version,
            mlflow_run_id=snapshot.run_id
        )

    except Exception:

        AUDIT_ERRORS.inc()

        logger.exception(
            "Inference audit failed"
        )

        raise HTTPException(
            status_code=503,
            detail="Audit database unavailable"
        )

    return PredictionOutput(
        inference_id=inference_id,
        prediction=prediction,
        model_name=settings.MODEL_NAME,
        model_version=snapshot.version,
        mlflow_run_id=snapshot.run_id,
        latency_ms=elapsed_ms(request),
        status="SUCCESS"
    )
