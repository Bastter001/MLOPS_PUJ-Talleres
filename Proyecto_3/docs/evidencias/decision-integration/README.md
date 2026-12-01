# Validacion de ramas alternativas - Grupo 8

Fecha: 2026-11-30

## Entorno

Namespace: mlops-validation
Airflow: imagen v7
Politica: 1.0
Origen: CONTROLLED_SYNTHETIC

## Resultados

- 91 pruebas automatizadas de Airflow aprobadas.
- Job Kubernetes completado exitosamente.
- Decision SKIP_TRAINING persistida en PostgreSQL.
- Decision REJECT persistida en PostgreSQL.
- Dos modelos de prueba registrados en MLflow.
- Alias champion de validacion conservado.

## Alcance metodologico

Se ejecutaron funciones reales del pipeline con
PostgreSQL y MLflow independientes.

Las entradas XCom fueron controladas y los datos
fueron sinteticos.

Las metricas de promocion fueron calculadas sobre
un conjunto de prueba comun de 100 registros.

La prueba no constituye un DAG Run integral ni una
ingestion adicional de la Data API del curso.

El registro controlled-history es exclusivamente
una inicializacion de datos de prueba.

La decision TRAIN del escenario de rechazo fue
establecida como condicion de entrada.

Los modelos de validacion no son modelos
productivos ni candidatos para FastAPI.

