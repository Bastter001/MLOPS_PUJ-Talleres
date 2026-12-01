# Proyecto 3

**Grupo 8 | MLOPS - Pontificia Universidad Javeriana**

Implementación de un sistema MLOps para estimar precios de inmuebles, desplegado en una máquina virtual Rocky Linux (NBAM02) con Kubernetes K3s. El sistema integra ingesta incremental, entrenamiento, registro de modelos, inferencia y observabilidad mediante contenedores y GitOps.

## 1. Integración continua y despliegue GitOps

Se configuraron los Secrets de GitHub Actions para autenticar la publicación de imágenes en DockerHub, sin almacenar los valores de las credenciales en el repositorio. Posteriormente se desplegó Argo CD para sincronizar los manifiestos de Kubernetes desde GitHub.

![Configuración de Secrets en GitHub Actions](./docs/readme-images/01-github-secrets.png)

*Configuración de Secrets en GitHub Actions.*

![Instalación inicial de Argo CD](./docs/readme-images/02-argocd-inicial.png)

*Instalación inicial de Argo CD.*


Se validó la sincronización con una aplicación de prueba y se incorporaron progresivamente la base de datos, los servicios y Airflow. El estado de cada aplicación se comprobó mediante Argo CD.

![Primera aplicación de validación GitOps](./docs/readme-images/03-gitops-smoke-test.png)

*Primera aplicación de validación GitOps.*

![Incorporación de la base de datos](./docs/readme-images/04-gitops-database.png)

*Incorporación de la base de datos.*

![Despliegue progresivo de servicios](./docs/readme-images/05-gitops-servicios.png)

*Despliegue progresivo de servicios.*

![Integración de Airflow y servicios adicionales](./docs/readme-images/06-gitops-airflow.png)

*Integración de Airflow y servicios adicionales.*


## 2. Orquestación e ingesta incremental

Se habilitó Apache Airflow y se creó el DAG `proyecto3_real_estate_mlops`. Cada ejecución solicita un lote del grupo 8, conserva la respuesta original en RAW, valida el esquema y la calidad, detecta nuevas categorías y drift, y prepara los registros CLEAN en PostgreSQL. El DAG decide si debe entrenar y, cuando corresponde, compara el candidato con el modelo productivo antes de promoverlo o rechazarlo.

![Acceso a Airflow](./docs/readme-images/07-airflow-acceso.png)

*Acceso a Airflow.*

![Registro del DAG del proyecto](./docs/readme-images/08-airflow-dags.png)

*Registro del DAG del proyecto.*

![Vista inicial del DAG](./docs/readme-images/09-airflow-dag-inicial.png)

*Vista inicial del DAG.*

![Ejecución del pipeline](./docs/readme-images/10-airflow-ejecucion.png)

*Ejecución del pipeline.*

![Detalle del DAG incremental](./docs/readme-images/11-airflow-pipeline.png)

*Detalle del DAG incremental.*


## 3. Entrenamiento y trazabilidad

Se integró MLflow para registrar experimentos, parámetros, métricas, modelos y artefactos. PostgreSQL almacena los metadatos y MinIO los artefactos. Se conservaron los identificadores de los lotes y sus roles TRAIN, VALIDATION y TEST para relacionar cada entrenamiento con sus datos. El alias `champion` identifica el modelo productivo.

![Experimentos registrados en MLflow](./docs/readme-images/12-mlflow-experimentos.png)

*Experimentos registrados en MLflow.*

![Trazabilidad de los lotes por ejecución y partición](./docs/readme-images/13-trazabilidad-lotes.png)

*Trazabilidad de los lotes por ejecución y partición.*


## 4. Inferencia y aplicación de usuario

Se desplegó FastAPI para consultar el modelo activo y realizar predicciones mediante `/predict`. El servicio consulta el alias `champion` y permite actualizar el modelo sin reiniciar el contenedor. Las inferencias se registran en PostgreSQL. Streamlit permite consultar el resumen del sistema, realizar predicciones y revisar los historiales de entrenamiento e inferencia.

![Documentación Swagger de FastAPI](./docs/readme-images/14-fastapi-swagger.png)

*Documentación Swagger de FastAPI.*

![Resumen de Streamlit durante la etapa del champion v2](./docs/readme-images/15-streamlit-resumen.png)

*Resumen de Streamlit durante la etapa del champion v2.*

![Prueba de predicción mediante Swagger](./docs/readme-images/16-fastapi-prediccion.png)

*Prueba de predicción mediante Swagger.*


## 5. Observabilidad y pruebas de carga

Se configuró Prometheus para recopilar métricas de inferencia y recursos, y Grafana para visualizarlas. Locust permitió evaluar la respuesta de FastAPI bajo distintos niveles de concurrencia. Se incorporó control de concurrencia para proteger el servicio frente a sobrecarga y se reconciliaron las solicitudes con Prometheus y PostgreSQL.

![Targets de Prometheus](./docs/readme-images/17-prometheus-targets.png)

*Targets de Prometheus.*

![Dashboards de Grafana](./docs/readme-images/18-grafana-dashboards.png)

*Dashboards de Grafana.*

![Prueba de carga en Locust](./docs/readme-images/19-locust-prueba.png)

*Prueba de carga en Locust.*

![Métricas de rendimiento durante la etapa del champion v2](./docs/readme-images/20-grafana-carga.png)

*Métricas de rendimiento durante la etapa del champion v2.*

![Dashboard de concurrencia y estabilidad](./docs/readme-images/21-grafana-concurrencia.png)

*Dashboard de concurrencia y estabilidad.*

## 6. Resultado de la última validación técnica

Los siguientes resultados provienen de las validaciones de terminal realizadas posteriormente a las capturas del Word (1 de diciembre de 2026). Las imágenes anteriores documentan etapas históricas y no representan necesariamente el estado final.

| Indicador | Resultado |
|---|---:|
| Aplicaciones Argo CD sincronizadas y saludables | 17/17 |
| Lotes procesados del grupo 8 | 4 |
| Registros CLEAN | 402.756 |
| Versiones registradas del modelo | 4 |
| Modelo productivo | Champion v4 |
| Promociones incrementales sin reinicio de FastAPI | 3 |
| Escenarios Locust con champion v4 aprobados | 3/3 |
| Inferencias exitosas en estos escenarios | 1.486/1.486 |
| Accesos HTTP validados desde NBAM02 | 10/10 |

Las dos pruebas de diez usuarios concurrentes alcanzaron 100 % de éxito, con P95 de 900 y 910 ms. Las ramas de omisión y rechazo se validaron mediante integración controlada, no mediante ejecuciones completas con nuevos lotes reales. No se ha confirmado el agotamiento de la fuente de datos.

## 7. Estructura del proyecto

- `airflow/`: DAG, ingesta, validación, entrenamiento y decisiones.
- `fastapi/`: servicio de inferencia y auditoría.
- `streamlit/`: interfaz de usuario.
- `mlflow/`: imagen y pruebas del servidor de seguimiento.
- `monitoring/`: Prometheus y Grafana.
- `locust/`: pruebas de carga y análisis de resultados.
- `gitops/`: manifiestos Kubernetes y aplicaciones Argo CD.
- `docs/`: documentación y evidencias.
- `../.github/workflows/`: automatización CI/CD del repositorio.

## 8. Acceso a los servicios

Con los port-forward en NBAM02 y el túnel SSH activos, las interfaces se consultan desde el equipo local:

| Servicio | Dirección local |
|---|---|
| Argo CD | `https://localhost:8080` |
| Airflow | `http://localhost:8081` |
| MLflow | `http://localhost:5000` |
| FastAPI | `http://localhost:8001/docs` |
| Streamlit | `http://localhost:8501` |
| Prometheus | `http://localhost:9090/targets` |
| Grafana | `http://localhost:3000` |
| Locust | `http://localhost:8089` |
| MinIO | `http://localhost:9001` |
| Data API (salud) | `http://localhost:8000/health` |

Las credenciales se gestionan mediante Secrets. No deben incluirse en GitHub. El DAG se mantuvo pausado al finalizar la validación para evitar consumir lotes adicionales de forma accidental.
