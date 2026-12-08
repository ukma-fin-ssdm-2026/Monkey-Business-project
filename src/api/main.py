"""
Інструмент: Claude
Застосування: Генерація конфігурації FastAPI, підключення роутерів та
налаштування автогенерації OpenAPI YAML через lifespan.
Верифікація: Перевірено вручну локальним запуском сервера,
підключення роутерів узгоджено командою.
Використання ШІ: Copilot — зареєстровано адмінський роутер керування
користувачами FR-023 у FastAPI.
Верифікація: Згенерував OpenAPI та перевірив наявність обох нових операцій;
API-тести перевірили їхню доступність та авторизацію.

Використання ШІ: Claude Code — підключення роутера звернень у підтримку (FR-025).

Використання ШІ: Claude Code — запуск і зупинка планувальника нагадувань
у lifespan (FR-016, REL-3). Верифікація: tests/test_reminders.py.

Використання ШІ: GitHub Copilot — підключено роутер аналітики до версійованого
API (FR-019–FR-021).
Верифікація: У Swagger UI перевірив, що GET-запит аналітики доступний під
префіксом /v1 і має схему відповіді AnalyticsOut.

Використання ШІ: Claude Code — підключення роутера AI-асистента (FR-022).
Верифікація: tests/test_ai_assistant.py.

Використання ШІ (Лаб09): Codex — обробка файлової помилки експорту
OpenAPI під час запуску (R10); перевірка ін'єкцією збою в reliability-тестах.
"""

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.responses import JSONResponse
import yaml
from pathlib import Path

from .errors import register_error_handlers
from . import auth, db, metrics, reminders
from .routers import (
    ai_assistant,
    analytics as analytics_router,
    boards,
    card_links,
    card_notes,
    cards,
    comments,
    admin_users,
    default_stages,
    mentors,
    stages,
    support,
)

SPEC_PATH = (
    Path(__file__).resolve().parents[2] / "docs" / "api" / "openapi-generated.yaml"
)
logger = logging.getLogger(__name__)
API_PREFIX = "/v1"


def save_openapi_spec(app: FastAPI):
    """Автоматичне збереження OpenAPI специфікації у YAML"""
    openapi_schema = app.openapi()

    SPEC_PATH.parent.mkdir(parents=True, exist_ok=True)

    with SPEC_PATH.open("w", encoding="utf-8") as f:
        yaml.dump(openapi_schema, f, sort_keys=False, allow_unicode=True)
    try:
        print(f"✅ OpenAPI специфікація автоматично згенерована у {SPEC_PATH}")
    except UnicodeEncodeError:
        print(f"[OK] OpenAPI spec generated at {SPEC_PATH}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        save_openapi_spec(app)
    except OSError:
        # The YAML export is optional at runtime; /openapi.json uses memory.
        # Explicit CLI/CI exports still fail through save_openapi_spec().
        logger.warning(
            "OpenAPI YAML export failed; API startup continues with in-memory schema",
            exc_info=True,
        )
    scheduler = reminders.start_scheduler() if reminders.reminders_enabled() else None
    try:
        yield
    finally:
        if scheduler is not None:
            scheduler.shutdown(wait=False)


app = FastAPI(
    title="Tech Interview Board API",
    version="0.2.0",
    description="REST API для трекера підготовки до технічних співбесід (Code-First).",
    lifespan=lifespan,
    docs_url="/api-docs",
    # Clean operationIds (list_cards instead of
    # list_cards_v1_boards__board_id__cards_get);
    # they also become the MCP tool names in mcp_server.py,
    # so handler names must stay unique.
    generate_unique_id_function=lambda route: route.name,
)

register_error_handlers(app)

# Інструмент: Codex
# Застосування: Підключення /metrics і збору метрик HTTP у FastAPI для FR-026.
# Верифікація: Перевірено тестами API, що /metrics доступний зі службовим
# токеном і відсутній у публічній схемі OpenAPI.
app.add_middleware(metrics.RequestMetricsMiddleware, api_prefix=API_PREFIX)
app.include_router(metrics.router)

app.include_router(boards.router, prefix=API_PREFIX)
app.include_router(analytics_router.router, prefix=API_PREFIX)
app.include_router(stages.router, prefix=API_PREFIX)
app.include_router(cards.router, prefix=API_PREFIX)
app.include_router(card_links.router, prefix=API_PREFIX)
app.include_router(card_notes.router, prefix=API_PREFIX)
app.include_router(ai_assistant.router, prefix=API_PREFIX)
app.include_router(comments.router, prefix=API_PREFIX)
app.include_router(mentors.mentors_router, prefix=API_PREFIX)
app.include_router(mentors.invitations_router, prefix=API_PREFIX)
app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(default_stages.router, prefix=API_PREFIX)
app.include_router(admin_users.router, prefix=API_PREFIX)
app.include_router(support.router, prefix=API_PREFIX)


@app.get(
    "/health",
    tags=["Meta"],
    summary="Перевірка стану сервісу",
    description=(
        "Повертає 200, якщо сервіс працює і база даних відповідає, інакше 503. "
        "Використовується зовнішнім моніторингом доступності (REL-1) "
        "і healthcheck контейнера."
    ),
    responses={503: {"description": "База даних недоступна"}},
)
def health() -> JSONResponse:
    if not db.database_is_available():
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "checks": {"database": "unavailable"}},
        )
    return JSONResponse({"status": "ok", "checks": {"database": "ok"}})


if __name__ == "__main__":
    save_openapi_spec(app)
