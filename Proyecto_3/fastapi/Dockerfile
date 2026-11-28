FROM python:3.13-slim

ARG GIT_SHA=unknown

LABEL org.opencontainers.image.revision=$GIT_SHA
LABEL org.opencontainers.image.title="Proyecto 3 FastAPI Grupo 8"

ENV GIT_COMMIT=$GIT_SHA \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt \
    && pip check

RUN groupadd --gid 10001 appuser \
    && useradd --uid 10001 \
       --gid 10001 \
       --create-home appuser

COPY --chown=10001:10001 src /app/src
COPY --chown=10001:10001 tests /app/tests

USER 10001:10001

RUN python -m unittest discover \
    -s /app/tests -p 'test_*.py' -v \
    && python -m compileall -q /app/src

EXPOSE 8000

CMD ["uvicorn", "src.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
