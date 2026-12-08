# Інструмент: Claude Code
# Застосування: Ревізія mb-api без моніторингу: лише контейнер API на порту 8000
# і масштабування до нуля, щоб не витрачати безкоштовний обсяг Container Apps.
# Зворотна дія до mb-api.jq; образ API, його змінні й секрети не змінюються.
# Верифікація: застосовано до результату mb-api.jq на підставній конфігурації —
# шаблон повернувся до початкового (docs/deployment.md). В Azure не застосовувався.

.properties.template
| .revisionSuffix = $revision
| .scale.minReplicas = 0
| .scale.maxReplicas = 1
| .containers |= map(select(.name != "metrics-proxy" and .name != "prometheus" and .name != "grafana"))
| .containers[] |= (
    if .name == "mb-api" then
      .env = ((.env // []) | map(select(.name != "API_LISTEN_PORT")))
      | if .probes == null then . else .probes |= map(
          if .httpGet.port == 8001 then .httpGet.port = 8000
          elif .tcpSocket.port == 8001 then .tcpSocket.port = 8000
          else . end) end
    else . end)
| .volumes = ((.volumes // []) | map(select(.name != "metrics-token")))
| {properties: {template: .}}
