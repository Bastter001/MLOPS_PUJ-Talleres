import json

import pandas as pd
import plotly.express as px
import streamlit as st

from src import api_client
from src import database
from src import settings

from src.presentation import (
    as_object,
    number,
    percentage,
    reason_labels
)


st.set_page_config(
    page_title="Real Estate MLOps",
    page_icon="🏠",
    layout="wide"
)


@st.cache_data(ttl=15)
def load_training_history():

    return database.training_history()


@st.cache_data(ttl=15)
def load_inference_summary():

    return database.inference_summary()


@st.cache_data(ttl=15)
def load_inference_history(limit):

    return database.inference_history(limit)


@st.cache_data(ttl=15)
def load_latency():

    return database.inference_latency()


@st.cache_data(ttl=15)
def load_reports(run_id):

    return database.validation_reports(run_id)


def show_comparison(comparison):

    if not isinstance(comparison, dict):

        return

    candidate = comparison.get(
        "candidate_metrics", {}
    )

    production = comparison.get(
        "production_metrics", {}
    )

    if not candidate or not production:

        return

    st.subheader(
        "Comparacion sobre el mismo TEST"
    )

    columns = st.columns(3)

    columns[0].metric(
        "Mejora MAE",
        percentage(
            comparison.get("mae_improvement")
        )
    )

    columns[1].metric(
        "Degradacion RMSE",
        percentage(
            comparison.get("rmse_degradation")
        )
    )

    columns[2].metric(
        "Decision",
        comparison.get("decision", "N/D")
    )

    rows = []

    for metric in ("mae", "rmse"):

        rows.extend([
            {
                "Metrica": metric.upper(),
                "Modelo": "Produccion anterior",
                "Valor": production.get(metric)
            },
            {
                "Metrica": metric.upper(),
                "Modelo": "Candidato",
                "Valor": candidate.get(metric)
            }
        ])

    figure = px.bar(
        pd.DataFrame(rows),
        x="Metrica",
        y="Valor",
        color="Modelo",
        barmode="group",
        color_discrete_sequence=[
            "#94a3b8",
            "#16836d"
        ]
    )

    st.plotly_chart(
        figure,
        use_container_width=True
    )

    st.dataframe(
        pd.DataFrame([
            production,
            candidate
        ], index=[
            "Produccion anterior",
            "Candidato"
        ]),
        use_container_width=True
    )

    st.caption(
        "MAPE se almacena como razon relativa."
    )

    st.caption(
        "Registros TEST: "
        + number(
            comparison.get("evaluation_records")
        )
    )

    if comparison.get(
        "evaluation_dataset_hash"
    ):

        st.code(
            comparison[
                "evaluation_dataset_hash"
            ]
        )


def overview(history, active_model):

    st.header("Resumen del sistema")

    latest = (
        history.iloc[0]
        if not history.empty
        else {}
    )

    summary = load_inference_summary()

    total_requests = (
        int(summary["requests"].sum())
        if not summary.empty
        else 0
    )

    columns = st.columns(4)

    columns[0].metric(
        "Registros CLEAN",
        number(
            latest.get("accumulated_records")
        )
    )

    columns[1].metric(
        "Champion",
        active_model.get("version", "N/D")
    )

    columns[2].metric(
        "Solicitudes registradas",
        total_requests
    )

    columns[3].metric(
        "Ultimo resultado",
        latest.get("final_status", "N/D")
    )

    st.subheader("Modelo activo")

    st.json(active_model)

    if history.empty:

        st.info(
            "Todavia no existen entrenamientos registrados."
        )

        return

    growth = history[[
        "execution_date",
        "accumulated_records"
    ]].dropna().sort_values(
        "execution_date"
    )

    if not growth.empty:

        st.subheader(
            "Crecimiento historico de CLEAN"
        )

        figure = px.line(
            growth,
            x="execution_date",
            y="accumulated_records",
            markers=True,
            labels={
                "execution_date": "Fecha UTC",
                "accumulated_records": "Registros"
            }
        )

        st.plotly_chart(
            figure,
            use_container_width=True
        )

    for _, row in history.iterrows():

        comparison = as_object(
            row.get("performance_change")
        )

        if (
            isinstance(comparison, dict)
            and comparison.get("candidate_metrics")
            and comparison.get("production_metrics")
        ):

            st.caption(
                "Ultima comparacion disponible: "
                + row["dag_run_id"]
            )

            show_comparison(comparison)

            break


def prediction_page():

    st.header("Prediccion inmobiliaria")

    st.write(
        "Introduce las caracteristicas de la "
        "vivienda. La prediccion utiliza el "
        "champion activo en FastAPI."
    )

    with st.form("prediction_form"):

        left, right = st.columns(2)

        with left:

            bed = st.number_input(
                "Habitaciones",
                min_value=0.0,
                value=3.0,
                step=1.0
            )

            bath = st.number_input(
                "Banos",
                min_value=0.0,
                value=2.0,
                step=0.5
            )

            acre_lot = st.number_input(
                "Terreno (acres)",
                min_value=0.0,
                value=0.23,
                step=0.01
            )

            house_size = st.number_input(
                "Area construida (pies cuadrados)",
                min_value=1.0,
                value=1837.0,
                step=1.0
            )

        with right:

            state = st.text_input(
                "Estado",
                "Texas"
            )

            city = st.text_input(
                "Ciudad",
                "Houston"
            )

            zip_code = st.text_input(
                "Codigo postal",
                "77001"
            )

        submitted = st.form_submit_button(
            "Predecir precio",
            type="primary"
        )

    if submitted:

        payload = {
            "bed": bed,
            "bath": bath,
            "acre_lot": acre_lot,
            "house_size": house_size,
            "state": state,
            "city": city,
            "zip_code": zip_code
        }

        try:

            with st.spinner(
                "Consultando FastAPI..."
            ):

                result = api_client.predict(
                    payload
                )

            st.session_state[
                "last_prediction"
            ] = result

            st.cache_data.clear()

        except api_client.APIError as exc:

            st.session_state.pop(
                "last_prediction",
                None
            )

            st.error(str(exc))

    result = st.session_state.get(
        "last_prediction"
    )

    if result:

        st.success(
            "Prediccion registrada correctamente"
        )

        columns = st.columns(3)

        columns[0].metric(
            "Precio estimado",
            number(result.get("prediction"), 2)
        )

        columns[1].metric(
            "Version utilizada",
            result.get("model_version", "N/D")
        )

        columns[2].metric(
            "Latencia",
            number(result.get("latency_ms"), 2)
            + " ms"
        )

        st.json(result)


def training_page(history):

    st.header(
        "Historial de entrenamiento"
    )

    if history.empty:

        st.info("No hay ejecuciones registradas")

        return

    columns = [
        "execution_date",
        "dag_run_id",
        "records_received",
        "accumulated_records",
        "training_decision",
        "candidate_version",
        "production_version",
        "promotion_decision",
        "final_status"
    ]

    st.dataframe(
        history[columns],
        use_container_width=True,
        hide_index=True
    )

    selected = st.selectbox(
        "Seleccionar ejecucion",
        history["dag_run_id"].tolist()
    )

    row = history[
        history["dag_run_id"] == selected
    ].iloc[0]

    st.subheader(
        "Justificacion de la decision"
    )

    reasons = reason_labels(
        row.get("training_reason")
    )

    if reasons:

        for reason in reasons:

            st.write("• " + reason)

    else:

        st.write(
            row.get("training_reason")
            or "Sin justificacion disponible"
        )

    if row.get("error_message"):

        st.error(row["error_message"])

    quality = as_object(
        row.get("quality_report")
    )

    if quality:

        st.subheader("Calidad del lote")

        columns = st.columns(4)

        columns[0].metric(
            "Recibidos",
            number(
                quality.get("records_received")
            )
        )

        columns[1].metric(
            "Validos",
            number(
                quality.get("records_valid")
            )
        )

        columns[2].metric(
            "Rechazados",
            number(
                quality.get("records_rejected")
            )
        )

        columns[3].metric(
            "Proporcion valida",
            percentage(
                quality.get("valid_ratio")
            )
        )

        with st.expander(
            "Reporte completo de calidad"
        ):

            st.json(quality)

    drift_report = as_object(
        row.get("drift_report")
    )

    drift = drift_report.get(
        "drift", {}
    )

    numeric = drift.get("numeric", {})

    if numeric:

        st.subheader("Data Drift")

        drift_rows = [
            {
                "Variable": column,
                "PSI": values.get("psi")
            }
            for column, values
            in numeric.items()
        ]

        figure = px.bar(
            pd.DataFrame(drift_rows),
            x="Variable",
            y="PSI"
        )

        figure.add_hline(
            y=drift.get("psi_threshold", 0.25),
            line_dash="dash",
            line_color="red",
            annotation_text="Umbral PSI"
        )

        st.plotly_chart(
            figure,
            use_container_width=True
        )

        with st.expander(
            "Reporte completo de drift"
        ):

            st.json(drift_report)

    categories = as_object(
        row.get("new_categories")
    )

    if categories:

        st.subheader("Categorias nuevas")

        st.metric(
            "Registros afectados",
            percentage(
                categories.get(
                    "new_category_ratio"
                )
            )
        )

        with st.expander(
            "Detalle de categorias"
        ):

            st.json(categories)

    show_comparison(
        as_object(
            row.get("performance_change")
        )
    )

    st.subheader(
        "Trazabilidad de validaciones"
    )

    reports = load_reports(selected)

    if not reports.empty:

        st.dataframe(
            reports[[
                "validation_type",
                "validation_status",
                "created_at"
            ]],
            hide_index=True,
            use_container_width=True
        )

        with st.expander(
            "Detalles de validacion"
        ):

            for _, report in reports.iterrows():

                st.markdown(
                    "**"
                    + report["validation_type"]
                    + "**"
                )

                st.json(report["details"])

    mlflow_run_id = row.get(
        "mlflow_run_id"
    )

    if mlflow_run_id:

        st.subheader("MLflow Run ID")

        st.code(mlflow_run_id)

        st.link_button(
            "Abrir MLflow",
            settings.MLFLOW_UI_URL
        )


def inference_page():

    st.header(
        "Historial de inferencias"
    )

    summary = load_inference_summary()

    if not summary.empty:

        figure = px.bar(
            summary,
            x="model_version",
            y="requests",
            color="status",
            barmode="group",
            labels={
                "model_version": "Version",
                "requests": "Solicitudes",
                "status": "Estado"
            }
        )

        st.plotly_chart(
            figure,
            use_container_width=True
        )

    st.subheader(
        "Latencia de inferencias exitosas"
    )

    st.dataframe(
        load_latency(),
        hide_index=True,
        use_container_width=True
    )

    st.caption(
        "Los percentiles con pocas observaciones "
        "son descriptivos y no constituyen una "
        "prueba de rendimiento."
    )

    limit = st.selectbox(
        "Registros recientes",
        [50, 100, 200, 500, 1000],
        index=2
    )

    events = load_inference_history(
        limit
    )

    st.dataframe(
        events[[
            "created_at",
            "model_version",
            "prediction",
            "status",
            "latency_ms",
            "inference_id"
        ]],
        hide_index=True,
        use_container_width=True
    )

    st.download_button(
        "Descargar historial CSV",
        data=events.to_csv(index=False),
        file_name="inference-history.csv",
        mime="text/csv"
    )

    if not events.empty:

        selected = st.selectbox(
            "Consultar inferencia",
            events["inference_id"].tolist()
        )

        event = events[
            events["inference_id"]
            == selected
        ].iloc[0]

        st.json(
            json.loads(
                event.to_json(
                    date_format="iso"
                )
            )
        )


st.title("Real Estate MLOps")

st.caption(
    "Proyecto final | Grupo 8 | "
    "Pipeline incremental de aprendizaje automatico"
)

with st.sidebar:

    st.header("Sistema")

    st.write("Grupo: 8")

    if st.button("Actualizar informacion"):

        st.cache_data.clear()

        st.rerun()

    try:

        active_model = api_client.model_info()

        st.success(
            "FastAPI disponible"
        )

        st.metric(
            "Champion",
            active_model.get("version", "N/D")
        )

    except api_client.APIError:

        active_model = {}

        st.error(
            "FastAPI no disponible"
        )

    st.caption(
        "Git: "
        + settings.GIT_COMMIT[:12]
    )


page = st.radio(
    "Navegacion",
    [
        "Resumen",
        "Prediccion",
        "Entrenamientos",
        "Inferencias"
    ],
    horizontal=True
)

try:

    if page == "Prediccion":

        prediction_page()

    elif page == "Resumen":

        overview(
            load_training_history(),
            active_model
        )

    elif page == "Entrenamientos":

        training_page(
            load_training_history()
        )

    elif page == "Inferencias":

        inference_page()

except Exception as exc:

    st.error(
        "No fue posible cargar la informacion."
    )

    st.caption(
        "Tipo de error: "
        + type(exc).__name__
    )
