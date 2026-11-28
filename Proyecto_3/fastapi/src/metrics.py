from prometheus_client import (
    Counter,
    Histogram,
    Gauge,
    Info
)


INFERENCE_REQUESTS = Counter(
    "inference_requests_total",
    "Total inference requests",
    ["status"]
)

INFERENCE_LATENCY = Histogram(
    "inference_latency_seconds",
    "Inference request latency",
    buckets=(
        0.005,
        0.01,
        0.025,
        0.05,
        0.1,
        0.25,
        0.5,
        1,
        2,
        5,
        10
    )
)

MODEL_READY = Gauge(
    "model_ready",
    "Whether an inference model is loaded"
)

MODEL_INFO = Info(
    "loaded_model",
    "Currently loaded inference model"
)

MODEL_RELOADS = Counter(
    "model_reload_total",
    "Model reload attempts",
    ["status"]
)

AUDIT_ERRORS = Counter(
    "inference_audit_errors_total",
    "Inference audit persistence errors"
)
