# Трекер підготовки до технічних співбесід

## Короткий опис

Інструмент для систематизації пошуку роботи та підготовки до співбесід. В основі - Канбан-дошка, де користувач додає вакансії та переміщує їх між етапами: Відгук, Скринінг, Технічне інтерв'ю, Офер. Система дозволяє зберігати вимоги вакансії, прикріплювати посилання на тестові завдання та вести нотатки з фідбеком від рекрутерів.

## Фінальний захист — 08.12.2026

- [Фінальний звіт](Labs/final-report.md) — реалізовані вимоги, демо-акаунти,
  сценарій демонстрації, докази якості, внесок команди та обмеження.
- [Реліз v0.2.0](https://github.com/ukma-fin-ssdm-2026/Monkey-Business-project/releases/tag/v0.2.0)
  і [CHANGELOG](CHANGELOG.md).
- Індивідуальні рефлексії: [Nikita Dyshlyuk](Labs/reflection_NikitaDyshlyuk.md),
  [Oleksii Volik](Labs/reflection_oleksii_volik.md),
  [Mykola Vashchenko](Labs/reflection_mykola.md),
  [Nazar Sydorchuk](Labs/reflection_nazar.md).
- [Відео індивідуального внеску Mykola Vashchenko](Labs/final_video_mykola.txt).
  Для учасників, які виступили на Занятті 11, зараховується запис виступу.
- [SonarCloud до та після рефакторингу](docs/refactoring/sonarcloud-report.md),
  [план тестування](docs/validation/test-plan.md),
  [журнал валідації та огляду ШІ-коду](docs/validation/review-log.md),
  [звіт про надійність](docs/reliability/reliability-report.md).
- [Політика використання ШІ — TeamCharter, §9](TeamCharter.md#9-використання-ші).
  Взаємна оцінка подається кожним учасником окремо через Google-форму курсу.

## CI Status
[![CI Test](https://github.com/ukma-fin-ssdm-2026/Monkey-Business-project/actions/workflows/ci.yml/badge.svg)](https://github.com/ukma-fin-ssdm-2026/Monkey-Business-project/actions/workflows/ci.yml)

## Документація API
**[GitHub Pages](https://ukma-fin-ssdm-2026.github.io/Monkey-Business-project/)**

## Розгорнута версія

Застосунок доступний онлайн: **https://www.interviewboard.app**. Backend API: https://mb-api.calmmeadow-96006ddf.northeurope.azurecontainerapps.io ([Swagger UI](https://mb-api.calmmeadow-96006ddf.northeurope.azurecontainerapps.io/api-docs)).

Як влаштовано розгортання в Azure і як його оновлювати — у [docs/deployment.md](docs/deployment.md).

## Запуск

Детальні інструкції щодо розгортання компонентів:
- **Бекенд та База даних:** [src/api/README.md](src/api/README.md)
- **Фронтенд:** [src/frontend/README.md](src/frontend/README.md)

Для доставки запрошень менторам потрібні Mailtrap Email Sending API token і `MAIL_FROM_EMAIL` з підтвердженого домену. Додайте їх у `.env` перед запуском; `MAILTRAP_SANDBOX=false` за замовчуванням. Для тестової скриньки задайте `MAILTRAP_SANDBOX=true` і `MAILTRAP_INBOX_ID`. Повна конфігурація — у [README API](src/api/README.md#надсилання-запрошень).
`export MAILTRAP_API_TOKEN="ваш_токен"`

Посилання в листі веде на `FRONTEND_URL` (за замовчуванням `http://localhost:5173`); після деплою фронтенду задайте його публічну адресу.

Запрошення діє сім днів. Новий ментор встановлює пароль при активації; наявний входить зі своїм поточним паролем. Форма картки підтримує початкові посилання й нотатку в одній транзакції, очищення необов’язкових полів і редагування посилань/нотаток.

## Команда

| Ім'я | GitHub | Роль (Lab 10) |
|---|---|---|
| Nikita Dyshlyuk | [@mytec0l](https://github.com/mytec0l) | CI/CD Data Analyst |
| Oleksii Volik | [@saoleksii](https://github.com/saoleksii) | DORA Analyst |
| Mykola Vashchenko | [@MykolaVashchenko](https://github.com/MykolaVashchenko) | Improvement Designer |
| Nazar Sydorchuk | [@punguiin](https://github.com/punguiin) | Documentation Owner |

## Стратегія розробки
Використовуємо GitHub Flow: зміни в `main` вносяться лише через Pull Request з проходженням CI та щонайменше одним схваленням. Стандарт кодування, обов'язкові інструменти, кроки огляду коду та критерії готовності описано в [політиці якості та огляду коду](./TeamCharter.md#5-політика-якості-та-огляду-коду).

## Артефакти вимог
- [Міні-ТЗ (Project Description)](Project-Description.md)
- [Вимоги до системи (FR та NFR)](./docs/requirements/requirements.md) — функціональні та нефункціональні вимоги (ISO 25010)
- [Користувацькі історії](./docs/requirements/user-stories.md) — користувацькі історії з критеріями прийняття (INVEST)
- [Матриця простежуваності (RTM)](./docs/requirements/rtm.md) — зв'язок User Stories → FR → NFR → Test Cases

## Артефакти архітектури
- [Архітектурний огляд](./docs/architecture/high-level-design.md) — обраний архітектурний стиль, ключові компоненти системи
- [Матриця простежуваності архітектури](./docs/architecture/traceability-matrix.md) — зв'язок вимог (FR/NFR/US) → компонент → проєктне рішення (ADR) → метод верифікації
- [Модель даних](./docs/architecture/data-model.md) — ER-модель, персональні та чутливі дані
- [Модель загроз (STRIDE)](./docs/architecture/threat-model.md) — ризики за схемою STRIDE та контрзаходи
- UML-діаграми (`./docs/architecture/uml/`):
  - [Діаграма компонентів](./docs/architecture/uml/component-diagram.png)
  - [Діаграма послідовності](./docs/architecture/uml/sequence-diagram.png)
  - [Діаграма розгортання](./docs/architecture/uml/deployment-diagram.png)
  - [ER-модель даних](./docs/architecture/uml/data-model.puml) ([*рендер*](./docs/architecture/uml/data-model.png))
- Архітектурні рішення (ADR):
  - [ADR-001: Frontend-архітектура (React + PWA)](./docs/architecture/decisions/ADR-001.md)
  - [ADR-002: Backend та база даних (FastAPI + PostgreSQL)](./docs/architecture/decisions/ADR-002.md)
  - [ADR-003: Система моніторингу (Prometheus + Grafana)](./docs/architecture/decisions/ADR-003.md)

## Артефакти API
- [Код API з анотаціями](./src/api/) — код API з анотаціями для автогенерації
- [OpenAPI специфікація](./docs/api/openapi-generated.yaml) — автоматично згенерована специфікація OpenAPI
- [Проєктні рішення (API Design)](./docs/api/api-design.md) — документація проєктних рішень
- [Атрибути якості](./docs/api/quality-attributes.md) — атрибути якості
- [Swagger UI](./docs/api/index.html) — сторінка Swagger UI

## Артефакти якості коду
- [Звіт огляду коду](./docs/code-quality/review-report.md) — огляд коду команди Spectrum і порівняння з ШІ-оглядом
- [Статичний аналіз](./docs/code-quality/static-analysis.md) — black, flake8, bandit, detect-secrets і Dependabot: результати, знахідки та рішення
- [Прогрес реалізації](./docs/code-quality/progress.md) — структура коду та реалізовані компоненти бекенду
- [Політика якості та огляду коду](./TeamCharter.md#5-політика-якості-та-огляду-коду) — стандарт кодування, обов'язкові інструменти, кроки огляду, Definition of Done
- Конфігурація перевірок: [`.pre-commit-config.yaml`](./.pre-commit-config.yaml), [`.flake8`](./.flake8), [`pyproject.toml`](./pyproject.toml), [`static-analysis.yml`](./.github/workflows/static-analysis.yml)

## Тестування — Лаб06

- [Модульні тести](./tests/) і [XML-звіт покриття](./coverage.xml).
- [Стратегія тестування](./docs/testing/testing-strategy.md) та [журнал налагодження](./docs/testing/debugging-log.md).
- Запуск із кореня: `python -m pytest`; генерує HTML/XML і перевіряє поріг 70% для всього `src/api` з урахуванням гілок.

## Валідація — Лаб07

- [План тестування](./docs/validation/test-plan.md) — сценарії TP-01–TP-14, власники, вимоги й команди запуску.
- [Журнал оглядів і результатів](./docs/validation/review-log.md) — відгук команди Spectrum, внесені зміни, огляд ШІ-коду та результати TP-03/TP-04.
- [Матриця простежуваності](./docs/requirements/rtm.md) і [JUnit-звіт локального прогону](./docs/validation/pytest-results.xml).
- [CI для порядку карток із PostgreSQL](./.github/workflows/lab07-card-order.yml).

## Надійність — Лаб09

- [Resilience Scavenger Hunt](./docs/reliability/scavenger-hunt.md) — ризики R1–R10 за категоріями A–E, ланцюги fault → error → failure і критичність.
- [Звіт про надійність](./docs/reliability/reliability-report.md) — виправлення «до/після», використані патерни, режими відмови й відновлення, відкриті ризики та бонус health check.
- Reliability-тести: [backend](./tests/reliability/) (R1–R3, R10) і [frontend](./src/frontend/tests/reliability.test.tsx) (R5–R8).
- Запуск: `python -m pytest tests/reliability --no-cov` із кореня та `npm run test:unit -- --run` у `src/frontend`.

## Перевірка продуктивності та інтерфейсу

- [Результати й відтворення](./docs/validation/nfr-review.md): вибрані пункти 10, 11, 15, 17, 18, 28, 29, 30 із review; 100 карток / 20 користувачів, p95 CRUD, адаптивність від 360 px та автоматизований час першої картки.
- `npm run test:nfr` у `src/frontend`; окремий ручний [workflow NFR](./.github/workflows/nfr.yml). Вимірювання потребують тестової БД і конфігурації API, зазначених у звіті.
- [Робота без мережі (REL-2)](./docs/validation/offline.md): черга переміщень карток в IndexedDB і Service Worker; браузерний тест `e2e/nfr/offline.spec.ts`.
- [Доступність розгорнутого API (REL-1)](./docs/validation/uptime.md): правило Prometheus і дашборд Grafana «Доступність API» за 7 днів; скрипт [`measure_uptime.py`](./scripts/measure_uptime.py) для разової перевірки ззовні.

## Аналітика CI/CD — Лаб10

- [Звіт DORA](./docs/ci-cd/dora-summary.md) — чотири метрики, черга й виконання, аналіз парами, першопричини, план покращень, дашборд і бонуси.
- [Сирі дані](./docs/ci-cd/metrics-raw.md) і [докази](./docs/ci-cd/evidence/) — 25 комітів і 93 запуски на `main` за 01–14.11.2026.
- [Розбір жовтневого інциденту на `main`](./docs/ci-cd/incident-review.md) — запуски не стартували через обмеження оплати GitHub-hosted раннерів.
- Автоматичний підрахунок метрик: [скрипт](./scripts/calculate_ci_metrics.py), [методика й запуск](./docs/ci-cd/README.md), [результат](./docs/ci-cd/metrics-auto.md), [звірка з ручним розрахунком](./docs/ci-cd/reconciliation.md). Відтворення без мережі: `python scripts/calculate_ci_metrics.py --offline`.
- Швидкий і повільний набори тестів: на PR — `CI / build`, повільний [Lab07 card ordering](./.github/workflows/lab07-card-order.yml) з PostgreSQL — лише на `main` і вручну.
- Пошук нестабільних тестів: ручний workflow [Lab10 flaky tests](./.github/workflows/lab10-flaky-tests.yml) 5 разів повторює повний набір тестів на одному коміті, а [скрипт](./scripts/find_flaky_tests.py) виводить тести з різним результатом між повторами.

## Документи проєкту
- [TeamCharter.md](./TeamCharter.md) — командний статут
- [Project-Description.md](./Project-Description.md) — опис проєкту
- [docs/TaskWorkflow.md](./docs/TaskWorkflow.md) — робочий процес завдань (issues)

## Використання ШІ
- **Інструмент:** Gemini
- **Застосування:** допомога у структуруванні розділів, оформленні Markdown-таблиць та підборі чітких, лаконічних формулювань для опису проєкту
- **Верифікація:** посилання, ролі учасників та зміст опису повністю перевірені й затверджені командою вручну

Оновлення для Лабораторної роботи 5:
- **Інструмент:** Claude
- **Застосування:** оновлення таблиці ролей і додавання розділу «Артефакти якості коду»
- **Верифікація:** наявність усіх файлів за посиланнями перевірено в репозиторії; ролі звірено з авторством артефактів Лабораторної роботи 5

Оновлення для проміжного оцінювання:
- **Інструмент:** Claude Code
- **Застосування:** розділ «Розгорнута версія» з адресами розгорнутого застосунку та посиланням на `docs/deployment.md`
- **Верифікація:** адреси перевірено HTTP-запитами до розгорнутих сервісів 01.11.2026

Оновлення для Лабораторної роботи 9:
- **Інструмент:** Claude Code
- **Застосування:** оновлення таблиці ролей і додавання розділу «Надійність — Лаб09»
- **Верифікація:** наявність файлів за посиланнями перевірено в репозиторії; розподіл ролей підтвердив відповідальний за документацію

Оновлення для Лабораторної роботи 10:
- **Інструмент:** Claude Code
- **Застосування:** оновлення таблиці ролей і додавання розділу «Аналітика CI/CD — Лаб10»
- **Верифікація:** наявність файлів за посиланнями перевірено в репозиторії; розподіл ролей підтвердив відповідальний за документацію

Оновлення фінального релізу 08.12.2026 — **Використання ШІ:** Codex; узгодження документації з кодом, версії та посилань на артефакти. Верифікація: перевірка локальних посилань і версій, генерація OpenAPI та цільові перевірки.
