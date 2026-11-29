import pendulum

from datetime import timedelta

from airflow.sdk import DAG

from airflow.providers.standard.operators.python import (
    PythonOperator,
    BranchPythonOperator
)

from airflow.providers.standard.operators.empty import (
    EmptyOperator
)

from src import pipeline_tasks as tasks


with DAG(
    dag_id="proyecto3_real_estate_mlops",

    description=(
        "Proyecto Final MLOps Grupo 8 - "
        "Incremental training and GitOps"
    ),

    start_date=pendulum.datetime(
        2026, 11, 26,
        tz="America/Bogota"
    ),

    schedule=None,

    catchup=False,

    max_active_runs=1,

    max_active_tasks=1,

    is_paused_upon_creation=True,

    default_args={
        "owner": "grupo8",
        "retries": 1,
        "retry_delay": timedelta(seconds=30),
        "on_failure_callback":
            tasks.failure_callback
    },

    tags=[
        "proyecto3",
        "grupo8",
        "mlops",
        "real-estate",
        "incremental"
    ]

) as dag:

    start = PythonOperator(
        task_id="start",
        python_callable=tasks.start_run
    )

    fetch = PythonOperator(
        task_id="fetch_batch_from_api",
        python_callable=tasks.fetch_batch,
        retries=0,
        execution_timeout=timedelta(minutes=4)
    )

    store = PythonOperator(
        task_id="store_raw_batch",
        python_callable=tasks.store_raw
    )

    validate_schema = PythonOperator(
        task_id="validate_schema",
        python_callable=tasks.validate_schema_task
    )

    validate_quality = PythonOperator(
        task_id="validate_data_quality",
        python_callable=tasks.validate_quality_task
    )

    preprocess = PythonOperator(
        task_id="preprocess_data",
        python_callable=tasks.preprocess_task,
        execution_timeout=timedelta(minutes=15)
    )

    categories = PythonOperator(
        task_id="detect_new_categories",
        python_callable=tasks.detect_categories_task,
        execution_timeout=timedelta(minutes=15)
    )

    drift = PythonOperator(
        task_id="detect_data_drift",
        python_callable=tasks.detect_drift_task,
        execution_timeout=timedelta(minutes=15)
    )

    decide = BranchPythonOperator(
        task_id="decide_training",
        python_callable=tasks.decide_training_task
    )

    skip = PythonOperator(
        task_id="skip_training",
        python_callable=tasks.skip_training_task
    )

    train = PythonOperator(
        task_id="train_candidate_model",
        python_callable=tasks.train_candidate_task,
        retries=0,
        execution_timeout=timedelta(minutes=60)
    )

    evaluate = PythonOperator(
        task_id="evaluate_candidate_model",
        python_callable=tasks.evaluate_candidate_task,
        execution_timeout=timedelta(minutes=15)
    )

    register = PythonOperator(
        task_id="register_candidate_in_mlflow",
        python_callable=tasks.register_candidate_task,
        execution_timeout=timedelta(minutes=10)
    )

    compare = PythonOperator(
        task_id="compare_with_production",
        python_callable=tasks.compare_production_task,
        execution_timeout=timedelta(minutes=15)
    )

    promotion_decision = BranchPythonOperator(
        task_id="decide_promotion",
        python_callable=tasks.decide_promotion_task
    )

    promote = PythonOperator(
        task_id="promote_model",
        python_callable=tasks.promote_model_task,
        retries=0
    )

    reject = PythonOperator(
        task_id="reject_model",
        python_callable=tasks.reject_model_task,
        retries=0
    )

    notify = PythonOperator(
        task_id="notify_or_log_result",
        python_callable=tasks.notify_result_task,
        trigger_rule="none_failed_min_one_success"
    )

    end = EmptyOperator(
        task_id="end"
    )

    (
        start
        >> fetch
        >> store
        >> validate_schema
        >> validate_quality
        >> preprocess
        >> categories
        >> drift
        >> decide
    )

    decide >> skip

    decide >> train

    (
        train
        >> evaluate
        >> register
        >> compare
        >> promotion_decision
    )

    promotion_decision >> [
        promote,
        reject
    ]

    [skip, promote, reject] >> notify >> end
