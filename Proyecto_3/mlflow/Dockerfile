FROM python:3.11.18-slim

ARG GIT_SHA=unknown

LABEL org.opencontainers.image.title="Proyecto 3 MLflow"
LABEL org.opencontainers.image.version="3.5.1"
LABEL org.opencontainers.image.revision="${GIT_SHA}"
LABEL org.opencontainers.image.source="https://github.com/Bastter001/MLOPS_PUJ-Talleres"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    GIT_COMMIT=${GIT_SHA} \
    HOME=/home/mlflow

WORKDIR /app

RUN groupadd --gid 10001 mlflow \
    && useradd --uid 10001 \
       --gid 10001 \
       --create-home \
       mlflow

COPY requirements.txt /app/requirements.txt

RUN python -m pip install \
    --no-cache-dir \
    -r /app/requirements.txt \
    && python -m pip check

COPY tests /app/tests

USER 10001:10001

RUN python -m unittest discover \
    -s /app/tests \
    -p 'test_*.py' -v

EXPOSE 5000

ENTRYPOINT ["mlflow"]

CMD ["server", "--host", "0.0.0.0", "--port", "5000"]
