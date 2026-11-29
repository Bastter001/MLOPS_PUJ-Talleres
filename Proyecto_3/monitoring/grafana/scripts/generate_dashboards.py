import json

from pathlib import Path


OUTPUT = (
    Path(__file__).resolve().parents[3]
    / "gitops"
    / "manifests"
    / "grafana"
    / "dashboards"
)

OUTPUT.mkdir(
    parents=True,
    exist_ok=True
)

DATASOURCE = {
    "type": "prometheus",
    "uid": "proyecto3-prometheus"
}


def panel(
    panel_id,
    title,
    expression,
    x,
    y,
    w=12,
    h=8,
    kind="timeseries",
    unit="short",
    legend="",
    description=""
):

    instant = kind == "stat"

    result = {
        "id": panel_id,
        "title": title,
        "description": description,
        "type": kind,
        "datasource": DATASOURCE,
        "gridPos": {
            "x": x,
            "y": y,
            "w": w,
            "h": h
        },
        "targets": [{
            "refId": "A",
            "expr": expression,
            "legendFormat": legend,
            "datasource": DATASOURCE,
            "instant": instant,
            "range": not instant
        }],
        "fieldConfig": {
            "defaults": {
                "unit": unit,
                "color": {
                    "mode": "palette-classic"
                }
            },
            "overrides": []
        },
        "options": {}
    }

    if kind == "stat":

        result["options"] = {
            "colorMode": "value",
            "graphMode": "none",
            "textMode": "auto",
            "reduceOptions": {
                "calcs": ["lastNotNull"],
                "fields": "",
                "values": False
            }
        }

    else:

        result["options"] = {
            "legend": {
                "displayMode": "table",
                "placement": "bottom",
                "showLegend": True,
                "calcs": ["lastNotNull", "max"]
            },
            "tooltip": {
                "mode": "multi",
                "sort": "desc"
            }
        }

    return result


def multi_panel(
    panel_id,
    title,
    expressions,
    x,
    y,
    unit="short",
    description=""
):

    result = panel(
        panel_id,
        title,
        expressions[0][0],
        x,
        y,
        unit=unit,
        description=description
    )

    result["targets"] = [
        {
            "refId": chr(65 + i),
            "expr": expression,
            "legendFormat": legend,
            "datasource": DATASOURCE,
            "instant": False,
            "range": True
        }

        for i, (expression, legend)
        in enumerate(expressions)
    ]

    return result


def dashboard(uid, title, panels):

    return {
        "id": None,
        "uid": uid,
        "title": title,
        "tags": [
            "MLOps",
            "Proyecto 3",
            "Grupo 8"
        ],
        "timezone": "browser",
        "schemaVersion": 39,
        "version": 1,
        "editable": False,
        "refresh": "10s",
        "time": {
            "from": "now-30m",
            "to": "now"
        },
        "templating": {
            "list": []
        },
        "annotations": {
            "list": []
        },
        "panels": panels
    }


TOTAL = '''
sum(inference_requests_total{job="fastapi"})
'''

RPS = '''
sum(rate(inference_requests_total{job="fastapi"}[1m]))
'''

RPS_STATUS = '''
sum by (status) (
    rate(inference_requests_total{job="fastapi"}[1m])
)
'''

ERROR_422 = '''
sum(inference_requests_total{job="fastapi",status="422"})
or vector(0)
'''

ERROR_RATE = '''
100 *
(
    sum(
        rate(inference_requests_total{
            job="fastapi",
            status=~"5.."
        }[1m])
    ) or vector(0)
)
/
clamp_min(
    sum(
        rate(inference_requests_total{
            job="fastapi"
        }[1m])
    ),
    0.000001
)
'''

AUDIT_ERRORS = '''
sum(inference_audit_errors_total{job="fastapi"})
'''

MEAN = '''
1000 *
sum(
    rate(inference_latency_seconds_sum{job="fastapi"}[1m])
)
/
sum(
    rate(inference_latency_seconds_count{job="fastapi"}[1m])
)
'''


def quantile(value):

    return f'''
        1000 *
        histogram_quantile(
            {value},
            sum by (le) (
                rate(
                    inference_latency_seconds_bucket{{
                        job="fastapi"
                    }}[1m]
                )
            )
        )
    '''


def cpu(container=None):

    selector = (
        f'container="{container}"'
        if container
        else 'container!=""'
    )

    grouping = (
        "sum"
        if container
        else "sum by (pod)"
    )

    return f'''
        1000 *
        {grouping}(
            rate(
                container_cpu_usage_seconds_total{{
                    job="kubernetes-cadvisor",
                    namespace="mlops",
                    cpu="total",
                    {selector}
                }}[1m]
            )
        )
    '''


def memory(container=None):

    selector = (
        f'container="{container}"'
        if container
        else 'container!=""'
    )

    grouping = (
        "sum"
        if container
        else "sum by (pod)"
    )

    return f'''
        {grouping}(
            container_memory_working_set_bytes{{
                job="kubernetes-cadvisor",
                namespace="mlops",
                {selector}
            }}
        )
    '''


# DASHBOARD 1: FASTAPI

inference_panels = [

    panel(
        1,
        "FastAPI scrape UP",
        'up{job="fastapi"}',
        0, 0, 6, 4,
        "stat"
    ),

    panel(
        2,
        "Modelo disponible",
        'model_ready{job="fastapi"}',
        6, 0, 6, 4,
        "stat"
    ),

    panel(
        3,
        "Champion activo",
        'loaded_model_info{job="fastapi"}',
        12, 0, 6, 4,
        "stat",
        legend="v{{model_version}}"
    ),

    panel(
        4,
        "Solicitudes acumuladas",
        TOTAL,
        18, 0, 6, 4,
        "stat"
    ),

    panel(
        5,
        "Solicitudes por segundo",
        RPS,
        0, 4,
        unit="reqps",
        legend="Total"
    ),

    panel(
        6,
        "Solicitudes por estado HTTP",
        RPS_STATUS,
        12, 4,
        unit="reqps",
        legend="HTTP {{status}}"
    ),

    multi_panel(
        7,
        "Latencia P50 / P95 / P99",
        [
            (quantile(0.50), "P50"),
            (quantile(0.95), "P95"),
            (quantile(0.99), "P99")
        ],
        0, 12,
        unit="ms",
        description=(
            "Incluye todos los estados HTTP. "
            "Percentiles estimados por histograma."
        )
    ),

    panel(
        8,
        "Latencia media",
        MEAN,
        12, 12,
        unit="ms",
        legend="Promedio"
    ),

    panel(
        9,
        "Errores HTTP 5xx (%)",
        ERROR_RATE,
        0, 20,
        unit="percent",
        legend="5xx"
    ),

    panel(
        10,
        "Errores de validacion HTTP 422",
        ERROR_422,
        12, 20, 6, 4,
        "stat"
    ),

    panel(
        11,
        "Errores de persistencia",
        AUDIT_ERRORS,
        18, 20, 6, 4,
        "stat"
    ),

    panel(
        12,
        "Cargas exitosas de modelos",
        'model_reload_total{job="fastapi",status="success"}',
        12, 24, 12, 4,
        "stat"
    ),

    panel(
        13,
        "Versiones del modelo observadas",
        'loaded_model_info{job="fastapi"}',
        0, 28, 24, 7,
        legend="v{{model_version}} - {{run_id}}",
        description=(
            "Versiones registradas desde que "
            "Prometheus inicio la recoleccion."
        )
    )

]

inference_panels[2]["options"]["textMode"] = "name"


# DASHBOARD 2: KUBERNETES

resource_panels = [

    panel(
        1,
        "CPU por Pod (millicores)",
        cpu(),
        0, 0,
        legend="{{pod}}"
    ),

    panel(
        2,
        "Memoria por Pod",
        memory(),
        12, 0,
        unit="bytes",
        legend="{{pod}}"
    ),

    panel(
        3,
        "CPU FastAPI (millicores)",
        cpu("fastapi"),
        0, 8,
        legend="FastAPI"
    ),

    panel(
        4,
        "Memoria FastAPI",
        memory("fastapi"),
        12, 8,
        unit="bytes",
        legend="FastAPI"
    ),

    panel(
        5,
        "CPU Airflow Scheduler (millicores)",
        cpu("scheduler"),
        0, 16,
        legend="Scheduler"
    ),

    panel(
        6,
        "Memoria Airflow Scheduler",
        memory("scheduler"),
        12, 16,
        unit="bytes",
        legend="Scheduler"
    ),

    panel(
        7,
        "Targets de recoleccion",
        'up',
        0, 24, 24, 7,
        legend="{{job}}"
    )

]


# DASHBOARD 3: LOAD TESTING

load_panels = [

    panel(
        1,
        "Throughput actual",
        RPS,
        0, 0, 6, 4,
        "stat",
        "reqps"
    ),

    panel(
        2,
        "P95 actual",
        quantile(0.95),
        6, 0, 6, 4,
        "stat",
        "ms"
    ),

    panel(
        3,
        "Errores HTTP 5xx",
        ERROR_RATE,
        12, 0, 6, 4,
        "stat",
        "percent"
    ),

    panel(
        4,
        "Champion",
        'loaded_model_info{job="fastapi"}',
        18, 0, 6, 4,
        "stat",
        legend="v{{model_version}}"
    ),

    panel(
        5,
        "Throughput durante carga",
        RPS_STATUS,
        0, 4,
        unit="reqps",
        legend="HTTP {{status}}"
    ),

    multi_panel(
        6,
        "Percentiles de latencia",
        [
            (quantile(0.50), "P50"),
            (quantile(0.95), "P95"),
            (quantile(0.99), "P99")
        ],
        12, 4,
        unit="ms"
    ),

    panel(
        7,
        "CPU FastAPI (millicores)",
        cpu("fastapi"),
        0, 12,
        legend="CPU"
    ),

    panel(
        8,
        "Memoria FastAPI",
        memory("fastapi"),
        12, 12,
        unit="bytes",
        legend="RAM"
    ),

    panel(
        9,
        "Tasa de errores internos",
        ERROR_RATE,
        0, 20,
        unit="percent",
        legend="HTTP 5xx"
    ),

    panel(
        10,
        "Errores de auditoria",
        AUDIT_ERRORS,
        12, 20,
        legend="Audit errors"
    )

]

load_panels[3]["options"]["textMode"] = "name"


dashboards = [

    (
        "01-fastapi-inference.json",
        dashboard(
            "proyecto3-fastapi",
            "01 - FastAPI Inference Monitoring",
            inference_panels
        )
    ),

    (
        "02-kubernetes-resources.json",
        dashboard(
            "proyecto3-kubernetes",
            "02 - Kubernetes Resource Monitoring",
            resource_panels
        )
    ),

    (
        "03-load-testing.json",
        dashboard(
            "proyecto3-load-testing",
            "03 - FastAPI Load Testing",
            load_panels
        )
    )

]



# DASHBOARD 4: CONCURRENCY AND STABILITY

concurrency_panels = [

    panel(
        1,
        "Inferencias activas",
        'inference_active{job="fastapi"}',
        0, 0, 6, 4,
        "stat"
    ),

    panel(
        2,
        "Rechazos acumulados por sobrecarga",
        'inference_overload_total{job="fastapi"}',
        6, 0, 6, 4,
        "stat"
    ),

    panel(
        3,
        "Errores de auditoria",
        'inference_audit_errors_total{job="fastapi"}',
        12, 0, 6, 4,
        "stat"
    ),

    panel(
        4,
        "FastAPI scrape UP",
        'up{job="fastapi"}',
        18, 0, 6, 4,
        "stat"
    ),

    multi_panel(
        5,
        "Inferencias activas y capacidad",
        [
            (
                'inference_active{job="fastapi"}',
                "Activas"
            ),
            (
                'vector(4)',
                "Capacidad configurada"
            )
        ],
        0, 4
    ),

    panel(
        6,
        "Solicitudes por estado HTTP",
        RPS_STATUS,
        12, 4,
        unit="reqps",
        legend="HTTP {{status}}"
    ),

    panel(
        7,
        "Espera de admision P95",
        '1000 * histogram_quantile(0.95, '
        'sum by(le)(rate('
        'inference_admission_wait_seconds_bucket'
        '{job="fastapi"}[1m])))',
        0, 12,
        unit="ms",
        legend="P95"
    ),

    panel(
        8,
        "Rechazos por sobrecarga por segundo",
        'rate(inference_overload_total'
        '{job="fastapi"}[1m])',
        12, 12,
        unit="reqps",
        legend="Sobrecarga"
    ),

    panel(
        9,
        "CPU FastAPI (millicores)",
        cpu("fastapi"),
        0, 20,
        legend="CPU"
    ),

    panel(
        10,
        "Memoria FastAPI",
        memory("fastapi"),
        12, 20,
        unit="bytes",
        legend="RAM"
    ),

    multi_panel(
        11,
        "Disponibilidad y modelo listo",
        [
            ('up{job="fastapi"}', "Scrape UP"),
            (
                'model_ready{job="fastapi"}',
                "Modelo listo"
            )
        ],
        0, 28
    ),

    panel(
        12,
        "Cambios de proceso observados",
        'changes(process_start_time_seconds'
        '{job="fastapi"}[5m])',
        12, 28,
        legend="Cambios en 5 minutos"
    )

]

dashboards.append(
    (
        "04-concurrency-stability.json",
        dashboard(
            "proyecto3-concurrency",
            "04 - FastAPI Concurrency and Stability",
            concurrency_panels
        )
    )
)


for filename, content in dashboards:

    path = OUTPUT / filename

    path.write_text(
        json.dumps(
            content,
            indent=2,
            ensure_ascii=False
        ) + "\n"
    )

    print(
        "DASHBOARD_CREATED:",
        filename,
        "PANELS:",
        len(content["panels"])
    )


print("GRAFANA_DASHBOARDS_GENERATED: SUCCESS")
