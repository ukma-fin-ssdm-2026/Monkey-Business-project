# Changelog

Усі помітні зміни проєкту фіксуються в цьому файлі. Формат —
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), версії —
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.2.0] - 2026-12-08

Фінальний реліз семестрового проєкту. Реалізований обсяг, докази якості,
демо та відомі обмеження описано у [фінальному звіті](Labs/final-report.md).
Порівняння з попереднім релізом: [v0.1.8…v0.2.0](https://github.com/ukma-fin-ssdm-2026/Monkey-Business-project/compare/v0.1.8...v0.2.0).

### Added:

- AI-асистент Gemini (FR-022): генерація питань співбесіди за даними
  вакансії та збереження результату як нотатки картки.
- Аналітика кандидата (FR-019–FR-021): активні й закриті заявки,
  накопичувальна воронка та конверсія за історією `card_moves`, фільтри дат.
- Нагадування (FR-016–FR-018): планувальник email, банер дедлайнів,
  позначення прострочених карток і вимкнення сповіщень для картки.
- Адміністрування (FR-023, FR-024, FR-026): блокування користувачів,
  стандартні етапи нових дошок і статистика використання в Grafana.
- Підтримка (FR-025): звернення кандидатів і менторів, відповіді
  адміністратора, статуси та оновлення списку кожні 3 секунди.
- Повне створення картки з початковими матеріалами, редагування посилань
  і нотаток, очищення необов'язкових полів і клієнтської сесії при виході.
- Фінальний звіт, індивідуальні рефлексії, відео внеску та навігація
  до артефактів захисту в README.

- Health check БД (`/health`) робить до 3 спроб `SELECT 1` з експоненційним
  відступом і full jitter у межах дедлайну 10 с; повторюються лише перехідні
  збої (обрив з'єднання, pool timeout).
- `scripts/calculate_ci_metrics.py`: локальний підрахунок чотирьох метрик
  DORA з GitHub Actions API (черга й виконання окремо, відтворення без
  мережі через `--offline`); тести — `tests/test_ci_metrics.py`.
- Ручний workflow `lab10-flaky-tests.yml` повторює повний набір тестів
  (pytest із PostgreSQL + Vitest) щонайменше 5 разів на одному коміті;
  `scripts/find_flaky_tests.py` виводить тести з різним результатом між
  повторами; тести — `tests/test_find_flaky_tests.py`.
- Ручний workflow `deploy-azure.yml` розгортає API (образ в Azure Container Registry, Container
  App `mb-api`) і фронтенд (Static Web App `mb-web`) в Azure; вхід через OIDC
  без збережених ключів Azure. Налаштування — `docs/deployment.md`.
- Щоденна зашифрована резервна копія БД у S3-сумісне сховище: образ і скрипти
  `deploy/backup/` (`pg_dump`, шифрування age відкритим ключем, rclone),
  скрипт відновлення й локальна перевірка `deploy/backup/test-roundtrip.sh`.
  Workflow `deploy-azure.yml` публікує образ і оновлює завдання Container
  Apps `mb-backup`. Створення завдання — `docs/deployment.md`.
- Вимірювання доступності для REL-1: правило Prometheus
  `interview_board:probe_ok` (опитування `/metrics` повернуло 200 за 2 с) і
  дашборд Grafana «Доступність API» з доступністю, простоєм і покриттям за
  7 днів; перевірка запитів — `monitoring/prometheus/tests/`. Скрипт
  `scripts/measure_uptime.py` опитує `/health` ззовні для разової перевірки;
  тести — `tests/test_measure_uptime.py`. Методика — `docs/validation/uptime.md`.
- Робота без мережі (REL-2): переміщення картки, що не дійшло до API,
  лишається на дошці, зберігається в IndexedDB і надсилається після
  відновлення зв'язку в порядку виконання; Service Worker кешує оболонку
  застосунку, додано маніфест PWA. Обмеження й перевірка —
  `docs/validation/offline.md`.

### Changed:

- Повільний набір тестів із PostgreSQL (`lab07-card-order.yml`) більше не
  запускається на pull request — лише після злиття в `main` і вручну
  (`workflow_dispatch`); на PR лишається швидкий набір `CI / build`.
- Діаграму розгортання приведено до фактичного розгортання на керованих
  сервісах Azure (Static Web Apps, Container Apps, керований PostgreSQL,
  Container Registry) замість VPS з nginx і Docker Compose; формулювання
  моделі загроз (TB-1, R1, R6) узгоджено з нею.
- `docs/deployment.md`: ручні кроки публікують образ в Azure Container
  Registry замість персонального GHCR; Grafana в ревізії з моніторингом
  отримує 0.25 vCPU / 0.5 GiB замість 1 vCPU / 2 GiB, а
  `monitoring/azure/mb-api-off.jq` вимикає моніторинг (лише API, масштабування
  до нуля), щоб вкладатися в безкоштовний обсяг; стан моніторингу в документації
  (`deployment.md`, `progress.md`, `high-level-design.md`,
  `quality-attributes.md`, ADR-003) узгоджено з розгорнутими Prometheus і
  Grafana.

### Fixed:

- Збереження порядку карток при переміщенні між етапами й усередині етапу;
  перевірки прав доступу ментора та відображення відкликання доступу.
- Лічильник спроб входу зберігається незалежно від відхиленого запиту;
  блокування після п'яти невдалих спроб триває 15 хвилин.
- Валідація URL, очищення необов'язкових полів і приховування чутливих
  вхідних даних у відповідях про помилки.
- R4: `validate_vacancy_url` перехоплює лише `ValueError` від `urlparse`
  і логує відхилення; дефект самого валідатора більше не маскується під
  невалідний URL.
- R9: MCP-сервер перевіряє, що відповідь `/v1/auth/login` — JSON-об'єкт
  із непорожнім рядком `access_token`, і інакше відмовляє з чіткою помилкою
  без витоку тіла відповіді.
- R5: frontend-тайм-аут 10 с охоплює й читання тіла відповіді, а не лише
  очікування заголовків.

### Known limitations:

- AI потребує окремого ключа Gemini; клієнтський тайм-аут становить 10 с,
  серверний — 60 с. Compose не передає ключ без додаткової конфігурації.
- У черзі офлайн-переміщень додана під час синхронізації дія може
  залишитися до наступного відкриття дошки або події відновлення мережі.
- Нагадування, моніторинг, пошта sandbox та інфраструктурні обмеження —
  [фінальний звіт, розділ 4](Labs/final-report.md#4-відомі-обмеження-та-наступні-кроки).
- Аудит production npm-залежностей виявив відомі вразливості React Router;
  оновлення залежностей є наступним кроком.

## [0.1.8] - 2026-11-01

### Changed:

- Посилання в листі-запрошенні ментора будується з `FRONTEND_URL`
  (за замовчуванням `http://localhost:5173`) замість захардкодженого
  `localhost`, щоб воно працювало після деплою.
  **Техніка:** Externalize Configuration.
- `docker-compose.yml` передає в API обов'язкову змінну `JWT_SECRET`;
  раніше контейнер підписував токени публічним development-ключем.
- Додано `src/frontend/public/staticwebapp.config.json`: Azure Static Web
  Apps повертає `index.html` для маршрутів SPA замість 404.

### Refactoring:

- Три однакові функції `_require_board` у `stages.py`, `cards.py`,
  `mentors.py` і копію `_require_card` у `comments.py` замінено спільними
  `require_board` і `require_card` у `src/api/routers/card_access.py`.
  **Техніка:** Extract Function.

## [0.1.7] - 2026-11-01

### Refactoring:

- Контейнер API запускається від непривілейованого користувача `app`
  замість root; запис дозволено лише в `docs/api`, куди API при старті
  генерує OpenAPI-специфікацію (SonarCloud `docker:S6471`).
  **Техніка:** Run as Non-Root User.
- Сторінці Swagger UI `docs/api/index.html` додано атрибут `lang="uk"`
  (SonarCloud `Web:S5254`).
  **Техніка:** Declare Document Language.

## [0.1.6] - 2026-11-01

### Refactoring:

- Зафіксовано production і development Python-залежності у lock-файлах
  із хешами та підключено `--require-hashes` у CI, деплої документації,
  статичному аналізі й Dockerfile.
  **Техніка:** Lock Dependency Versions.
- Прибрано службовий коментар із generated OpenAPI, який не відтворювався
  генератором і спричиняв помилку перевірки drift.
  **Техніка:** Keep Generated Artifacts Reproducible.

## [0.1.5] - 2026-11-01

### Refactoring:

- Оновлено `mutmut` з недоступної для binary-only інсталяції версії `2.5.1`
  до `3.8.1`, яка має Python wheel.
  **Техніка:** Upgrade Dependency Version.

## [0.1.4] - 2026-10-31

### Refactoring:

- У CI, деплої документації та Dockerfile додано
  `--only-binary=:all:` для встановлення Python-залежностей, щоб заборонити
  збірку пакетів із вихідного коду та виконання setup-скриптів.
  **Техніка:** Constrain Build Dependencies.

## [0.1.3] - 2026-10-31

### Refactoring:

- Закріплено GitHub Action `peaceiris/actions-gh-pages` на повному SHA
  `84c30a85c19949d7eee79c4ff27748b70285e453`.
  **Техніка:** Pin Dependency Version.

## [0.1.2] - 2026-10-31

### Refactoring:

- Видалено непотрібний параметр `scope="function"` із залежності
  репозиторіїв у `src/api/db.py`.
  **Техніка:** Simplify Method Call.

## [0.1.1] - 2026-10-31

### Refactoring:

- Прибрано fallback-пароль PostgreSQL із Docker Compose та залишено
  обов'язкову змінну середовища `POSTGRES_PASSWORD`.
  **Техніка:** Externalize Configuration.
- Додано регресійні перевірки, що секрет не зберігається в Compose або CI.
  **Техніка:** Characterization Test.
- Картку в `CardItem` і закриття модальних вікон по фону в `CardModal` та
  `MentorsPanel` переведено з клікабельних `div` на нативні кнопки
  (SonarCloud `typescript:S6848`).
  **Техніка:** Substitute Algorithm.
- Атрибут `autoFocus` у `NewCardForm` і `StageColumn` замінено функцією
  `focusOnMount` (SonarCloud `typescript:S9379`).
  **Техніка:** Extract Function.
- Дві копії перевірки доступу до картки `_require_card` у `card_links.py` і
  `card_notes.py` замінено спільною функцією `require_card` у
  `src/api/routers/card_access.py`.
  **Техніка:** Extract Function.
- Повторювану обгортку екранів сторінки `InvitationPage.tsx` винесено в
  компонент `InvitationStatusScreen`.
  **Техніка:** Extract Component.

## Використання ШІ

- **Інструменти:** Copilot; Claude — записи `[0.1.7]` і доповнення `[0.1.1]`.
- **Застосування:** оформлення записів про виконані рефакторинги та релізи.
- **Верифікація:** записи звірено з комітами, тегами та перевірками.
Оновлення фінального релізу 08.12.2026 — **Використання ШІ:** Codex; узгодження документації з кодом, версії та посилань на артефакти. Верифікація: перевірка локальних посилань і версій, генерація OpenAPI та цільові перевірки.
