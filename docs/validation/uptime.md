# Доступність розгорнутого API (REL-1)

08.12.2026. Пункт 16 із remaining-work-review.pdf.

**Вимога.** REL-1 ([requirements.md](../requirements/requirements.md)): час безвідмовної роботи системи ≥ 99 % протягом періоду тестової експлуатації. Ціль уточнено в розділі «Надійність» [quality-attributes.md](../api/quality-attributes.md): не більше 100 хвилин простою за 7 днів.

Вимірювання використовує вже розгорнуті Prometheus і Grafana ([deployment.md](../deployment.md#статистика-використання-fr-026)); раннери GitHub і нові ресурси Azure не потрібні.

## Методика

- Prometheus раз на хвилину опитує `GET /metrics` API ([`prometheus.yml`](../../monitoring/prometheus/prometheus.yml)). Як і `/health`, цей маршрут повертає `503`, коли база даних недоступна ([`metrics.py`](../../src/api/metrics.py)), тож вимірюється доступність API разом із PostgreSQL.
- Правило запису [`rules/availability.yml`](../../monitoring/prometheus/rules/availability.yml) щохвилини зберігає ряд `interview_board:probe_ok`: `1`, якщо опитування повернуло `200` не довше ніж за 2 секунди, інакше `0`.
- Дашборд Grafana **«Доступність API Interview Board (REL-1)»** ([`availability.json`](../../monitoring/grafana/dashboards/availability.json), адреса `/grafana/d/interview-board-availability`) показує за останні 7 днів:

| Панель | Запит PromQL | Зміст |
|---|---|---|
| Доступність | `100 * avg_over_time(interview_board:probe_ok[7d])` | частка вдалих хвилин серед виміряних; ціль ≥ 99 % |
| Простій | `count_over_time(…[7d]) - sum_over_time(…[7d])` | кількість невдалих хвилин; ціль ≤ 100 |
| Покриття вимірюваннями | `100 * count_over_time(…[7d]) / (7 * 24 * 60)` | частка хвилин тижня, за які є вимірювання |

REL-1 вважається підтвердженою, коли доступність ≥ 99 % **і** покриття близьке до 100 %. Хвилини без вимірювань не зараховуються ні як робота, ні як простій — про них говорить лише покриття.

## Обмеження

- **Prometheus працює в тій самій репліці, що й API.** Якщо зупиняється вся репліка, вимірювань за цей час немає: такий простій видно як падіння покриття, а не доступності.
- **Моніторинг в Azure працює не постійно**: через обмеження безкоштовного обсягу його вмикають лише на час демонстрацій ([deployment.md](../deployment.md#увімкнення-й-вимкнення-моніторингу)), тож семиденного вікна в Azure немає — дашборд показує доступність від моменту ввімкнення.
- **Історія зберігається лише в межах репліки.** Нова ревізія (кожне розгортання API) починає збір заново, тож повні 7 днів можливі лише за тиждень без розгортань. Щоб зберігати історію між ревізіями, каталог `/prometheus` треба винести на постійний том (Azure Files) — цього не зроблено.
- Опитується `/metrics`, а не `/health`: окремий маршрут Prometheus без додаткового експортера перевірити не може.
- Доступність не враховує коректність відповідей `/v1` ([scavenger-hunt.md](../reliability/scavenger-hunt.md)) і не охоплює фронтенд (Static Web Apps).

## Розгортання

Правило входить в образ `mb-prometheus`, дашборд — в образ `mb-grafana`. Щоб вони з'явилися в Azure, повторіть кроки 2–3 розділу [Статистика використання (FR-026)](../deployment.md#статистика-використання-fr-026). Локально — команда `docker compose` з [src/api/README.md](../../src/api/README.md#статистика-використання-fr-026), дашборд: `http://127.0.0.1:3001/d/interview-board-availability`.

Перевірка запитів на штучному ряді (100 опитувань, із них 5 невдалих і 5 повільних → 90 %, 10 хвилин простою):

```sh
docker run --rm -v "$PWD/monitoring/prometheus:/p:ro" --entrypoint promtool \
  prom/prometheus:v3.5.0 test rules /p/tests/availability.test.yml
```

## Разова перевірка ззовні

Скрипт [`scripts/measure_uptime.py`](../../scripts/measure_uptime.py) опитує `/health` з будь-якого комп'ютера (Python 3.11+ без додаткових пакетів) і рахує ті самі показники. Він доповнює Prometheus поглядом ззовні Azure, але постійно не працює.

```sh
python scripts/measure_uptime.py probe \
  --url https://mb-api.calmmeadow-96006ddf.northeurope.azurecontainerapps.io/health \
  --duration-min 15 > samples.jsonl
python scripts/measure_uptime.py report < samples.jsonl
```

Скрипт пише виміри в стандартний вивід і читає їх зі стандартного вводу, тож сам не відкриває шляхів з аргументів. `report --format json` друкує зведення як JSON; кілька файлів можна з'єднати через `cat`.

Тести: `python -m pytest tests/test_measure_uptime.py --no-cov`.

## Результати

| Вимірювання | Період (UTC) | Опитувань | Невдалих | Доступність | REL-1 |
|---|---|---|---|---|---|
| Разова перевірка ззовні | 08.12.2026, 14:25–14:39 | 15 | 0 | 100 % | не оцінюється: 15 хв із 7 днів |
| 7 днів, Prometheus | — | — | — | — | вимірювання ще не розпочато |

Разова перевірка лише підтверджує, що API відповідав у ці 15 хвилин; виміри — [`smoke-2026-12-08.jsonl`](evidence/uptime/smoke-2026-12-08.jsonl), зведення — [`smoke-2026-12-08.json`](evidence/uptime/smoke-2026-12-08.json). Вона не доводить REL-1.

Вимірювання почнеться після ввімкнення моніторингу з оновленими образами. Повні 7 днів можливі лише за постійно ввімкненого моніторингу; інакше запишіть у другий рядок фактичний період і значення трьох панелей дашборда та додайте знімок екрана в [`evidence/uptime/`](evidence/uptime/).

## Використання ШІ

- **Інструмент:** Claude Code.
- **Застосування:** правило Prometheus, дашборд Grafana, скрипт разової перевірки з тестами та цей документ.
- **Верифікація:** `promtool test rules` для [`availability.test.yml`](../../monitoring/prometheus/tests/availability.test.yml) пройшов у контейнері `prom/prometheus:v3.5.0`; образ `monitoring/prometheus` зібрано локально (збірка виконує `promtool check rules`); `tests/test_measure_uptime.py` (17 тестів) пройшли; скрипт прогнано проти розгорнутого `/health`. Образ Grafana запущено локально: дашборд «Доступність API» завантажився через API Grafana (5 панелей); із даними Prometheus його не переглядали. Оновлені образи в Azure не розгорнуто.
