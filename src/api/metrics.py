# Інструмент: Codex
# Застосування: Захищений маршрут /metrics, підрахунки FR-026 і метрики HTTP
# за шаблоном маршруту, методом та кодом відповіді.
# Верифікація: Перевірено тести авторизації, відмови БД та агрегації запитів
# до різних дошок, а також зчитування метрик через Prometheus у Docker Compose.

from __future__ import annotations

import os
from hmac import compare_digest
from time import perf_counter
from typing import Annotated

from fastapi import APIRouter, HTTPException, Security
from fastapi.routing import APIRoute
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from . import db

router = APIRouter(include_in_schema=False)
bearer = HTTPBearer(auto_error=False)
http_metrics = CollectorRegistry()
request_count = Counter(
    "interview_board_http_requests_total",
    "Number of API requests.",
    ("route", "method", "status"),
    registry=http_metrics,
)
request_duration = Histogram(
    "interview_board_http_request_duration_seconds",
    "API request duration in seconds.",
    ("route", "method", "status"),
    buckets=(0.01, 0.025, 0.05, 0.1, 0.2, 0.3, 0.5, 1, 2, 5, 10),
    registry=http_metrics,
)
http_methods = frozenset(
    {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE", "CONNECT"}
)


class RequestMetricsMiddleware:
    def __init__(self, app: ASGIApp, *, api_prefix: str) -> None:
        self.app = app
        self.api_prefix = api_prefix
        self.api_path_start = f"{api_prefix}/"

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith(self.api_path_start):
            await self.app(scope, receive, send)
            return

        start = perf_counter()

        def observe(status: int) -> None:
            matched_route = scope.get("route")
            route = "unmatched"
            if isinstance(matched_route, APIRoute):
                route = matched_route.path_format
                # Lazy router inclusion exposes the route before the app's prefix.
                if not route.startswith(self.api_path_start):
                    route = f"{self.api_prefix}{route}"
            method = scope["method"] if scope["method"] in http_methods else "OTHER"
            request_count.labels(route, method, str(status)).inc()
            request_duration.labels(route, method, str(status)).observe(
                perf_counter() - start
            )

        response_started = False

        async def send_with_metrics(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
                observe(message["status"])
            await send(message)

        try:
            await self.app(scope, receive, send_with_metrics)
        except Exception:
            if not response_started:
                observe(500)
            raise


@router.get("/metrics")
def scrape_metrics(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)],
) -> Response:
    token = os.getenv("METRICS_SCRAPE_TOKEN")
    if not token:
        raise HTTPException(status_code=404)
    if credentials is None or not compare_digest(
        credentials.credentials.encode(), token.encode()
    ):
        raise HTTPException(status_code=401, headers={"WWW-Authenticate": "Bearer"})

    try:
        totals = db.usage_totals()
    except (SQLAlchemyError, RuntimeError) as exc:
        raise HTTPException(
            status_code=503, detail="Metrics database unavailable"
        ) from exc

    # Keep each database snapshot local to its scrape, including concurrent scrapes.
    usage_metrics = CollectorRegistry()
    usage = Gauge(
        "interview_board_usage",
        "Current number of records in the database.",
        ("entity",),
        registry=usage_metrics,
    )
    for entity, total in totals.items():
        usage.labels(entity).set(total)

    return Response(
        content=generate_latest(http_metrics) + generate_latest(usage_metrics),
        headers={"Content-Type": CONTENT_TYPE_LATEST},
    )
