FROM python:3.12-slim

ARG GIT_SHA=unknown

LABEL org.opencontainers.image.title="Proyecto 3 Streamlit"
LABEL org.opencontainers.image.revision="${GIT_SHA}"

ENV GIT_COMMIT="${GIT_SHA}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app \
    HOME=/home/appuser

WORKDIR /app

RUN groupadd --gid 10001 appuser \
    && useradd --uid 10001 \
       --gid 10001 \
       --create-home appuser

COPY requirements.txt .

RUN pip install --no-cache-dir \
    -r requirements.txt \
    && pip check

COPY --chown=10001:10001 src/ /app/src/
COPY --chown=10001:10001 tests/ /app/tests/
COPY --chown=10001:10001 .streamlit/ /app/.streamlit/

USER 10001

RUN python -m unittest discover \
    -s /app/tests \
    -p 'test_*.py' -v

RUN python -m compileall -q /app/src

EXPOSE 8501

CMD ["streamlit", "run", "/app/src/app.py"]
