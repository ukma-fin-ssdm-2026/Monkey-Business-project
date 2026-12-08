# Запуск API

## AI-асистент (FR-022)

`POST /v1/boards/{board_id}/cards/{card_id}/ai-questions` генерує питання
співбесіди через Gemini й зберігає їх як нотатку картки з джерелом `ai`.
Виклик доступний власнику-кандидату та адміністратору.

- У середовищі процесу API задайте `GEMINI_API_KEY` (також підтримується
  `GOOGLE_API_KEY`). Ключ зберігайте поза репозиторієм.
- `GEMINI_MODEL` необов'язкова; типова модель — `gemini-3.1-flash-lite`.
- Для Docker Compose додайте до `services.api.environment` у власному
  `compose.override.yaml` запис `GEMINI_API_KEY: ${GEMINI_API_KEY:?GEMINI_API_KEY must be set}`,
  задайте значення в `.env` і виконайте
  `docker compose -f docker-compose.yml -f compose.override.yaml up -d --build`.
  Сам `.env` без запису
  в конфігурації Compose не передає ключ у контейнер.
- В Azure передайте ключ через секрет Container App — [deployment.md](../../docs/deployment.md#api).
- Без ключа або при недоступності провайдера API відповідає `503`.
  Серверний тайм-аут Gemini — 60 с, спільний клієнтський — 10 с;
  тривала генерація може продовжуватися після помилки у браузері.

## Початковий обліковий запис адміністратора (FR-023)

Після запуску бази даних і застосування міграцій створіть адміністратора з
довіреного середовища командою `python -m src.api.create_admin`. Команда
використовує `DATABASE_URL`, запитує email і двічі пароль без відображення
введення та зберігає пароль у хешованому вигляді. Для Docker Compose виконайте
її в контейнері API: `docker compose exec -it api python -m src.api.create_admin`.
Публічна реєстрація (`/v1/auth/register`) як і раніше дозволяє лише кандидатів.

## Docker Compose (API + PostgreSQL)

```bash
docker compose up -d --build
```

- Контейнер `api` при старті застосовує міграції (`alembic upgrade head`) і запускає uvicorn; API доступне на http://localhost:3000.
- Контейнер `db` — PostgreSQL 17. Порт опубліковано лише на `127.0.0.1`. Дані зберігаються в томі `pgdata` між перезапусками; `docker compose down -v` їх видаляє.
- Змінні можна задати у файлі `.env` у корені репозиторію: `POSTGRES_PASSWORD` і `JWT_SECRET` є обов'язковими (`JWT_SECRET` — ключ підпису токенів, щонайменше 32 байти, напр. `openssl rand -hex 32`); `FRONTEND_URL` — адреса фронтенду для посилань у листах-запрошеннях (за замовчуванням `http://localhost:5173`), а `POSTGRES_DB` і `POSTGRES_USER` за замовчуванням мають значення `interview_board`; `POSTGRES_PORT` (`5432`) і `API_PORT` (`3000`) — необов'язкові. Якщо порт 5432 зайнятий локальним PostgreSQL: `POSTGRES_PORT=5434 docker compose up -d`.

## Статистика використання (FR-026)

Задайте `METRICS_SCRAPE_TOKEN` і `GRAFANA_ADMIN_PASSWORD` у локальному `.env`. Згенеруйте кожне значення окремо через `openssl rand -hex 32`. Запустіть стек із кореня репозиторію.

```bash
docker compose -f docker-compose.yml -f compose.monitoring.yml up -d --build
```

Відкрийте Grafana на `http://127.0.0.1:3001/d/interview-board-usage` і ввійдіть як `admin` із заданим паролем. Після першого опитування Prometheus (до хвилини після старту сервісу) дашборд покаже загальні кількості користувачів, дошок і карток. Для ручної перевірки зареєструйте кандидата, створіть картку на його дошці й звірте всі три зміни після наступного опитування.

[`GET /metrics`](metrics.py) використовує окремий Bearer-токен Prometheus. Без налаштованого секрету повертає `404`, із відсутнім або неправильним токеном — `401`, при недоступній БД — `503`. Метрики запитів `/v1/*` групуються за шаблоном маршруту, методом і кодом відповіді. [Налаштування в Azure](../../docs/deployment.md#статистика-використання-fr-026).

## Надсилання запрошень

Конфігурація передається через середовище процесу або `.env` Docker Compose:

| Змінна | Призначення |
|---|---|
| `MAILTRAP_API_TOKEN` | Токен Mailtrap Email Sending для реальної доставки або Email Testing для sandbox |
| `MAIL_FROM_EMAIL` | Обов’язкова адреса відправника; для реальної доставки домен підтверджений у Mailtrap |
| `MAIL_FROM_NAME` | Ім’я відправника, за замовчуванням `Interview Board` |
| `MAILTRAP_SANDBOX` | `false` — реальна доставка (за замовчуванням); `true` — лише тестова скринька |
| `MAILTRAP_INBOX_ID` | Обов’язковий лише в sandbox; більше не зашитий у коді |
| `FRONTEND_URL` | Публічна адреса фронтенду для `/invitations/{token}` |

### Нагадування про дедлайн (FR-016, FR-018, REL-3)

Фоновий планувальник APScheduler працює всередині процесу API й раз на `REMINDER_INTERVAL_MINUTES` хвилин (за замовчуванням 2, щоб лист ішов не пізніше ніж за 5 хв після моменту «24 години до дедлайну», REL-3) надсилає власнику дошки лист про активні картки з увімкненими сповіщеннями, дедлайн яких настане менш ніж за 24 години. Кожна спроба записується в `reminder_log` зі статусом `sent` або `failed` (унікально за карткою, дедлайном і каналом), тож лист не дублюється, а після зміни дедлайну надсилається знову. Якщо пошта недоступна, статус `failed` і наступний запуск повторить спробу. У застосунку ті самі картки показує банер на дошці кандидата.

| Змінна | Призначення |
|---|---|
| `REMINDERS_ENABLED` | `true` вмикає планувальник; за замовчуванням `false` (тести й локальний запуск без листів) |
| `REMINDER_INTERVAL_MINUTES` | Період перевірки, за замовчуванням `2` |

У Azure Container Apps (Consumption) репліка має бути постійно запущена (`minReplicas ≥ 1`), інакше планувальник не працює, коли реплік нуль.

Планувальник розрахований на одну репліку API; за кількох реплік унікальний ключ у `reminder_log` не дає записати дубль, але лист можливий двічі в рідкісній гонці.

Відсутня конфігурація або відмова провайдера дає `503`, транзакція запрошення відкочується. Sandbox не підтверджує доставку на email адресата. Після налаштування production-провайдера перевірте лист на контрольованій тестовій адресі, активацію, коментар і відкликання доступу. Unit та HTTP-тести підміняють надсилання й не відправляють реальні листи.

Запрошення діє сім днів від `invited_at`. Прострочене або відкликане можна надіслати повторно з новим токеном. Активація блокує записи запрошення й користувача в транзакції PostgreSQL: чинний пароль не перезаписується, одночасне прийняття одноразове. Міграція БД для цих змін не потрібна.

## Локально (uvicorn з автоперезавантаженням)

```bash
pip install -r requirements.txt
docker compose up -d db
export DATABASE_URL=postgresql+psycopg://interview_board:interview_board@localhost:5432/interview_board  # pragma: allowlist secret
alembic upgrade head
uvicorn src.api.main:app --reload --port 3000
python -m src.api.main   # згенерувати docs/api/openapi-generated.yaml без запуску сервера (БД не потрібна)
```

- Swagger UI: http://localhost:3000/api-docs
- Специфікація OpenAPI (JSON, генерується автоматично з коду): http://localhost:3000/openapi.json
- Специфікація OpenAPI (YAML): [`docs/api/openapi-generated.yaml`](../../docs/api/openapi-generated.yaml) — оновлюється при кожному запуску сервера

## Шар доступу до даних

- Роутери (`routers/`) і `auth.py` працюють лише з інтерфейсами репозиторіїв (`repositories/base.py`) та доменними сутностями (`domain.py`) і не імпортують SQLAlchemy.
- Реалізація для PostgreSQL — `repositories/sql.py` (таблиці та репозиторії). Транзакція на запит і вибір реалізації — `db.py`. Щоб змінити СУБД, достатньо нової реалізації інтерфейсів і заміни `build_repositories` у `db.py`.
- Схема змінюється лише міграціями: `alembic revision --autogenerate -m "опис"` → переглянути файл у `migrations/versions/` → `alembic upgrade head`. Alembic дублює CHECK-обмеження для `Enum`-колонок: зайві `sa.CheckConstraint(...)` у згенерованій міграції треба прибрати, інакше PostgreSQL відхилить її.

# MCP-сервер

`src/api/mcp_server.py` генерує MCP-сервер з FastAPI-застосунку (`FastMCP.from_fastapi`):
кожна кінцева точка стає інструментом, який AI-агент (Claude Code, Claude Desktop, Cursor)
може викликати. Назва інструмента — `operationId` (`list_cards`, `create_card`, `move_card`, ...),
опис і параметри беруться з анотацій API. Окремо запускати uvicorn не потрібно — запити
обробляються застосунком у тому ж процесі, але йому потрібна база даних.

Інструментами стають усі кінцеві точки, крім `/v1/auth/*`: картки, посилання, етапи, нотатки
та `health`. Ендпоінти дошки вимагають JWT, тому MCP-сервер сам входить через `/v1/auth/login`
від імені облікового запису з `MCP_USER_EMAIL` / `MCP_USER_PASSWORD` і додає Bearer-токен до
кожного запиту (після закінчення 24-годинного токена — входить повторно). Агент має права
цього користувача: кандидат — повний доступ до своєї дошки, ментор — лише читання.
Без цих змінних працює тільки `health`, а решта інструментів повертає помилку з підказкою.

Підготовка:

1. Запустіть API та PostgreSQL: `docker compose up -d --build` (контейнер `api` застосовує міграції).
2. Зареєструйте кандидата, від імені якого працюватиме агент: `POST /v1/auth/register`, наприклад
   через Swagger UI (http://localhost:3000/api-docs). Разом з обліковим записом створюється його
   дошка з чотирма стандартними етапами.
3. Задайте змінні середовища: `DATABASE_URL` (як у розділі «Локально» вище), а також
   `MCP_USER_EMAIL` і `MCP_USER_PASSWORD` — email і пароль цього кандидата.

```bash
python -m src.api.mcp_server   # stdio-транспорт
```

Підключення до Claude Code (з кореня репозиторію). Агент запускає сервер окремим процесом,
тому `python` має бути інтерпретатором зі встановленими залежностями — інакше процес падає
на імпорті, а Claude Code показує лише `Failed to connect — Connection closed`:

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
claude mcp add interview-board -e DATABASE_URL="$DATABASE_URL" -e MCP_USER_EMAIL="$MCP_USER_EMAIL" -e MCP_USER_PASSWORD="$MCP_USER_PASSWORD" -- "$PWD/.venv/bin/python" -m src.api.mcp_server
claude mcp get interview-board   # Status: ✔ Connected
```

Якщо сервер уже додано без цих змінних, спершу видаліть його: `claude mcp remove interview-board -s local`.

Для Claude Desktop / Cursor — у конфігурацію MCP-серверів:

```json
{
  "mcpServers": {
    "interview-board": {
      "command": "/шлях/до/Monkey-Business-project/.venv/bin/python",
      "args": ["-m", "src.api.mcp_server"],
      "cwd": "/шлях/до/Monkey-Business-project",
      "env": {
        "DATABASE_URL": "значення DATABASE_URL з розділу вище",
        "MCP_USER_EMAIL": "<email>",
        "MCP_USER_PASSWORD": "<пароль>"
      }
    }
  }
}
```

`board_id` повертає `GET /v1/boards` («мої дошки»): кандидат отримує дошку, створену під час
реєстрації (`access: owner`), ментор — дошки, до яких прийняв запрошення (`access: mentor`).
Адміністратору список чужих дошок не повертається; він відкриває дошку за відомим `board_id`.

```bash
curl -H "Authorization: Bearer <access_token>" http://localhost:3000/v1/boards
```

Оновлення фінального релізу 08.12.2026 — **Використання ШІ:** Codex; узгодження документації з кодом, версії та посилань на артефакти. Верифікація: перевірка локальних посилань і версій, генерація OpenAPI та цільові перевірки.
