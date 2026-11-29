FROM grafana/grafana:13.3.2-ubuntu

ARG GIT_SHA=unknown

LABEL org.opencontainers.image.title="Proyecto 3 Grafana"
LABEL org.opencontainers.image.revision="${GIT_SHA}"

ENV GIT_COMMIT="${GIT_SHA}"

USER 472

EXPOSE 3000
