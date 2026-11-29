FROM python:3.12-slim

ARG GIT_SHA=unknown

LABEL org.opencontainers.image.title="Proyecto 3 Locust"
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
       --create-home appuser \
    && mkdir -p /reports \
    && chown 10001:10001 /reports

COPY requirements.txt .

RUN pip install --no-cache-dir \
    -r requirements.txt \
    && pip check

COPY --chown=10001:10001 src/ /app/src/
COPY --chown=10001:10001 tests/ /app/tests/
COPY --chown=10001:10001 scripts/analyze_results_v2.py /app/scripts/
COPY --chown=10001:10001 locustfile.py /app/

USER 10001

RUN python -m unittest discover \
    -s /app/tests \
    -p 'test_*.py' \
    -v

RUN locust --version \
    && locust -f /app/locustfile.py --list

EXPOSE 8089

ENTRYPOINT ["locust", "-f", "/app/locustfile.py"]

CMD ["--web-host", "0.0.0.0", "--web-port", "8089"]
