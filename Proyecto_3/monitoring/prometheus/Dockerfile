FROM prom/prometheus:v3.5.0

ARG GIT_SHA=unknown

LABEL org.opencontainers.image.title="Proyecto 3 Prometheus"
LABEL org.opencontainers.image.revision="${GIT_SHA}"

ENV GIT_COMMIT="${GIT_SHA}"

USER 65534:65534

RUN /bin/prometheus --version \
    && /bin/promtool --version

EXPOSE 9090
