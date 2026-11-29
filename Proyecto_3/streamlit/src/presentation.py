import json
import math


REASON_LABELS = {
    "DATA_GROWTH":
        "Crecimiento del volumen de datos",

    "DATA_DRIFT":
        "Cambio en la distribucion de los datos",

    "NEW_CATEGORIES":
        "Aparicion de categorias nuevas",

    "MODEL_PERFORMANCE_DEGRADATION":
        "Degradacion del modelo en produccion",

    "QUALITY_GATE_FAILED":
        "Calidad insuficiente del lote",

    "DUPLICATE_BATCH":
        "Lote duplicado",

    "INSUFFICIENT_RECENT_DATA":
        "Datos recientes insuficientes"
}


def as_object(value, default=None):

    if default is None:
        default = {}

    if isinstance(value, (dict, list)):
        return value

    if isinstance(value, str):

        try:

            return json.loads(value)

        except json.JSONDecodeError:

            return default

    return default


def number(value, decimals=0):

    try:

        value = float(value)

        if not math.isfinite(value):

            return "N/D"

        return (
            f"{value:,.{decimals}f}"
            .replace(",", "_")
            .replace(".", ",")
            .replace("_", ".")
        )

    except (TypeError, ValueError):

        return "N/D"


def percentage(value):

    try:

        result = float(value) * 100

        if not math.isfinite(result):

            return "N/D"

        return number(result, 2) + "%"

    except (ValueError, TypeError):

        return "N/D"


def reason_labels(value):

    reasons = as_object(
        value,
        default=[]
    )

    if not isinstance(reasons, list):

        return []

    result = []

    for reason in reasons:

        if not isinstance(reason, dict):

            continue

        code = reason.get(
            "code",
            "UNKNOWN"
        )

        result.append(
            REASON_LABELS.get(
                code,
                code
            )
        )

    return result
