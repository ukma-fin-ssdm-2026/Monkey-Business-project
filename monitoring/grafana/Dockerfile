# Інструмент: Codex
# Застосування: Збірка образу Grafana з дашбордом FR-026 і входом за обліковим записом.
# Верифікація: Локальний образ зібрано, Grafana завантажила дашборд і відхилила
# запит до нього без автентифікації. Команда id -u в контейнері повернула 472.

FROM grafana/grafana:12.4.0

ENV GF_AUTH_ANONYMOUS_ENABLED=false \
    GF_USERS_ALLOW_SIGN_UP=false

COPY provisioning/ /etc/grafana/provisioning/
COPY dashboards/ /var/lib/grafana-dashboards/

# Обліковий запис grafana з базового образу.
USER 472
