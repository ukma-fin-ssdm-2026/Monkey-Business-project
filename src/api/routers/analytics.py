"""Read-only analytics for a candidate's board (FR-019–FR-021).

Використання ШІ: GitHub Copilot — додано захищений endpoint аналітики з
включним періодом дат, доступом власника дошки та повною OpenAPI-документацією.
Верифікація: У Swagger UI перевірив параметри дат, приклади помилок і відповідь
для дошки кандидата та переконався, що інші ролі не мають доступу.
"""

from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status

from .. import analytics
from ..auth import UserRole, require_roles
from ..db import Repos
from ..domain import User
from ..errors import error_responses
from ..schemas import AnalyticsOut, AnalyticsPeriod
from .card_access import require_board

router = APIRouter(prefix="/boards/{board_id}/analytics", tags=["Analytics"])
Candidate = Annotated[User, Depends(require_roles(UserRole.candidate))]


@router.get(
    "",
    response_model=AnalyticsOut,
    status_code=status.HTTP_200_OK,
    summary="Аналітика карток і конверсії етапів",
    description=(
        "Повертає аналітику лише для кандидата-власника дошки. Обов'язкові "
        "from_date і to_date — календарні дати YYYY-MM-DD у UTC; обидві межі "
        "включні, а from_date має бути не пізніше to_date. Діапазон формує "
        "когорту за cards.created_at. active_count і closed_count показують "
        "поточні статуси карток цієї когорти (rejected та offer_accepted "
        "вважаються закритими). stages повертає всі етапи дошки у порядку "
        "order_index; card_count — кількість унікальних карток когорти, що "
        "досягли цього етапу або пізнішого за журналом card_moves. "
        "conversion_rate — відсоток переходу від попереднього етапу; для "
        "першого етапу або нульової кількості на попередньому етапі значення "
        "null. Статуси та досягнутий прогрес відображають стан на момент "
        "запиту, а не на кінець вибраного періоду (FR-019–FR-021)."
    ),
    responses=error_responses(
        "Дошку не знайдено",
        "Некоректний board_id, дата або діапазон дат; from_date має бути не пізніше to_date",
        examples={
            422: {
                "invalid_period": {
                    "summary": "Дата початку пізніше за дату завершення",
                    "value": {
                        "error": {
                            "code": "VALIDATION_ERROR",
                            "message": "Запит містить невалідні поля",
                            "details": [
                                {
                                    "field": "query",
                                    "message": (
                                        "Value error, from_date не може бути пізніше "
                                        "за to_date"
                                    ),
                                }
                            ],
                            "request_id": "req_example",
                            "documentation": (
                                "https://github.com/ukma-fin-ssdm-2026/Monkey-Business-"
                                "project/blob/main/docs/api/api-design.md#validation"
                            ),
                        }
                    },
                },
                "invalid_date": {
                    "summary": "Дата не відповідає формату YYYY-MM-DD",
                    "value": {
                        "error": {
                            "code": "VALIDATION_ERROR",
                            "message": "Запит містить невалідні поля",
                            "details": [
                                {
                                    "field": "query.from_date",
                                    "message": (
                                        "Input should be a valid date or datetime, "
                                        "invalid character in year"
                                    ),
                                    "provided_value": "not-a-date",
                                }
                            ],
                            "request_id": "req_example",
                            "documentation": (
                                "https://github.com/ukma-fin-ssdm-2026/Monkey-Business-"
                                "project/blob/main/docs/api/api-design.md#validation"
                            ),
                        }
                    },
                },
            },
        },
    ),
)
def get_board_analytics(
    period: Annotated[AnalyticsPeriod, Query()],
    board_id: UUID = Path(..., description="Ідентифікатор дошки кандидата"),
    user: Candidate = None,
    repos: Repos = None,
) -> AnalyticsOut:
    require_board(repos, board_id, user)
    start = datetime.combine(period.from_date, time.min, tzinfo=timezone.utc)
    end = datetime.combine(
        period.to_date + timedelta(days=1), time.min, tzinfo=timezone.utc
    )
    cards = repos.cards.list_created_between(board_id, start, end)
    if repos.card_moves is None:
        raise RuntimeError("Репозиторій історії переміщень карток не налаштовано")
    history = repos.card_moves.list_for_board(board_id)
    return analytics.build_analytics(
        from_date=period.from_date,
        to_date=period.to_date,
        stages=repos.stages.list_for_board(board_id),
        cards=cards,
        history=history,
    )
