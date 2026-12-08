# Інструмент: Codex
# Застосування: Збірка образу Prometheus з адресою API, заданою під час збірки.
# Верифікація: Локальний образ зібрано, promtool перевірив конфігурацію,
# Prometheus зчитав метрики API в Docker Compose.

FROM prom/prometheus:v3.5.0

ARG API_SCHEME=http
ARG API_HOST=api:8000
USER root
COPY prometheus.yml /etc/prometheus/prometheus.yml
COPY rules/ /etc/prometheus/rules/
RUN sed -i -e "s|__API_SCHEME__|${API_SCHEME}|g" \
    -e "s|__API_HOST__|${API_HOST}|g" /etc/prometheus/prometheus.yml \
    && promtool check config --syntax-only /etc/prometheus/prometheus.yml \
    && promtool check rules /etc/prometheus/rules/*.yml
USER nobody
