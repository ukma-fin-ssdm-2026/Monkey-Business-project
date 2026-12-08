# Інструмент: Codex
# Застосування: Підготовка ревізії mb-api з Prometheus, NGINX і входом Grafana за паролем.
# Верифікація: Патч сформовано з конфігурації mb-api без застосування.
# Вхід як admin через /grafana/ та відмову анонімному запиту перевірено локально.
# Оновлення 08.12.2026 (Claude Code): Grafana за замовчуванням отримує 0.25 vCPU / 0.5 GiB
# замість 1 vCPU / 2 GiB, щоб довше вкладатися в безкоштовний обсяг Container Apps.
# Верифікація: локальний контейнер Grafana з такими лімітами — docs/deployment.md.

def env($name; $value): {name: $name, value: $value};
def secret($name; $ref): {name: $name, secretRef: $ref};
def image($name): "\($registry)/\($name):\($tag)";

.properties as $app
| $app.configuration.ingress.fqdn as $host
| $app.template
| .revisionSuffix = $revision
| .scale.minReplicas = 1
| .scale.maxReplicas = 1
| .containers |= map(select(.name != "metrics-proxy" and .name != "prometheus" and .name != "grafana"))
| .containers[] |= (
    if .name == "mb-api" then
      .image = image("mb-api")
      | del(.resources.ephemeralStorage)
      | .env = ((.env // []) | map(select(.name != "API_LISTEN_PORT" and .name != "METRICS_SCRAPE_TOKEN")))
        + [env("API_LISTEN_PORT"; "8001"), secret("METRICS_SCRAPE_TOKEN"; "metrics-scrape-token")]  # pragma: allowlist secret
      | if .probes == null then . else .probes |= map(
          if .httpGet.port == 8000 then .httpGet.port = 8001
          elif .tcpSocket.port == 8000 then .tcpSocket.port = 8001
          else . end) end
    else . end)
| .containers += [
    {
      name: "metrics-proxy",
      image: image("mb-metrics-proxy"),
      resources: {cpu: 0.25, memory: "0.5Gi"}
    },
    {
      name: "prometheus",
      image: image("mb-prometheus"),
      resources: {cpu: 0.25, memory: "0.5Gi"},
      args: ["--config.file=/etc/prometheus/prometheus.yml", "--storage.tsdb.path=/prometheus", "--web.listen-address=127.0.0.1:9090"],
      volumeMounts: [{volumeName: "metrics-token", mountPath: "/run/secrets"}]
    },
    {
      name: "grafana",
      image: image("mb-grafana"),
      # Необов'язкові --arg grafana_cpu / grafana_memory збільшують ресурси без зміни файла.
      resources: {
        cpu: (($ARGS.named.grafana_cpu // "0.25") | tonumber),
        memory: ($ARGS.named.grafana_memory // "0.5Gi")
      },
      env: [
        env("PROMETHEUS_URL"; "http://127.0.0.1:9090"),
        env("GF_SERVER_HTTP_ADDR"; "127.0.0.1"),
        env("GF_SERVER_ROOT_URL"; "https://\($host)/grafana/"),
        env("GF_SERVER_SERVE_FROM_SUB_PATH"; "true"),
        env("GF_SECURITY_COOKIE_SECURE"; "true"),
        env("GF_SECURITY_ADMIN_USER"; "admin"),
        secret("GF_SECURITY_ADMIN_PASSWORD"; "grafana-admin-password"),  # pragma: allowlist secret
        env("GF_AUTH_BASIC_ENABLED"; "true"),
        env("GF_AUTH_DISABLE_LOGIN_FORM"; "false")
      ]
    }
  ]
| .volumes = ((.volumes // []) | map(select(.name != "metrics-token")))
  + [{name: "metrics-token", storageType: "Secret", secrets: [{secretRef: "metrics-scrape-token", path: "metrics_scrape_token"}]}]  # pragma: allowlist secret
| {properties: {template: .}}
