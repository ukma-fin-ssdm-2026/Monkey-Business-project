"""
Інструмент: Claude
Застосування: Написання ендпоінтів для ресурсу Cards із забезпеченням REST-семантики
(HTTP-методи, статус-коди) та OpenAPI анотацій.
Верифікація: Перевірено вручну через Swagger UI працездатність усіх ендпоінтів та
формат відповідей, узгоджено командою.

Використання ШІ: Claude Code — запис історії переміщень (card_moves) при
створенні картки та її переміщенні між етапами (US-006).
Верифікація: tests/test_card_moves.py.

Ресурс: Vacancy Cards (`/boards/{board_id}/cards`).

Покриває FR-004–FR-010 (створення, редагування, переміщення, видалення картки
вакансії). Ресурсна мапа відповідає рекомендаціям курсу: іменник у множині,
дія "move" — як під-ресурс (POST .../move), бо це не проста заміна полів,
а бізнес-операція з побічними ефектами (перерахунок позицій інших карток).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Path, Query, status

from ..auth import CandidateOrAdmin, CurrentUser
from ..db import Repos
from ..domain import Card, CardLink, CardMoveRecord, CardNote, User, utcnow
from ..errors import NotFoundError, error_responses
from ..repositories.base import Repositories
from ..schemas import (
    CardCreate,
    CardListResponse,
    CardMove,
    CardOut,
    CardStatus,
    CardUpdate,
    PaginationMeta,
)
from .card_access import require_board

router = APIRouter(prefix="/boards/{board_id}/cards", tags=["Cards"])


def _require_card(repos: Repositories, board_id: UUID, card_id: UUID) -> Card:
    card = repos.cards.get(card_id)
    if card is None or card.board_id != board_id:
        raise NotFoundError(f"Картку {card_id} на дошці {board_id} не знайдено")
    return card


def _record_move(
    repos: Repositories,
    card: Card,
    from_stage_id: Optional[UUID],
    to_stage_id: UUID,
    user: User,
) -> None:
    """Пише перехід в історію (US-006); у тестах із неповним набором
    репозиторіїв історії може не бути."""

    card_moves = getattr(repos, "card_moves", None)
    if card_moves is None:
        return
    card_moves.add(
        CardMoveRecord(
            card_id=card.id,
            board_id=card.board_id,
            from_stage_id=from_stage_id,
            to_stage_id=to_stage_id,
            moved_by=user.id,
        )
    )


def _require_stage(repos: Repositories, board_id: UUID, stage_id: UUID) -> None:
    # Without this check an unknown stage_id fails the foreign key and
    # surfaces as a 500 instead of a 404.
    stage = repos.stages.get(stage_id)
    if stage is None or stage.board_id != board_id:
        raise NotFoundError(f"Етап {stage_id} на дошці {board_id} не знайдено")


@router.get(
    "",
    response_model=CardListResponse,
    status_code=status.HTTP_200_OK,
    summary="Список карток вакансій на дошці",
    description=(
        "Повертає картки дошки з опційною фільтрацією за етапом і статусом "
        "(FR-003, FR-006). Пагінація на основі зсуву (offset), бо дошка — "
        "обмежений набір карток (до ~100), а не безкінечна стрічка."
    ),
    responses=error_responses(
        "Дошку не знайдено",
        "Невалідний фільтр або параметри пагінації",
        examples={
            404: {
                "board_not_found": {
                    "summary": "Дошку не знайдено",
                    "value": {
                        "error": {
                            "code": "NOT_FOUND",
                            "message": "Дошку не знайдено",
                            "details": [],
                            "request_id": "req_example",
                            "documentation": (
                                "https://github.com/ukma-fin-ssdm-2026/Monkey-Business-"
                                "project/blob/main/docs/api/api-design.md#error-handling"
                            ),
                        }
                    },
                }
            },
            422: {
                "invalid_query": {
                    "summary": "Невалідні параметри",
                    "value": {
                        "error": {
                            "code": "VALIDATION_ERROR",
                            "message": "Запит містить невалідні поля",
                            "details": [
                                {
                                    "field": "query.limit",
                                    "message": "Input should be less than or equal to 100",
                                    "provided_value": "500",
                                }
                            ],
                            "request_id": "req_example",
                            "documentation": (
                                "https://github.com/ukma-fin-ssdm-2026/Monkey-Business-project/blob"
                                "/main/docs/api/api-design.md#validation"
                            ),
                        }
                    },
                }
            },
        },
    ),
)
def list_cards(
    board_id: UUID = Path(..., description="Ідентифікатор дошки-власника карток"),
    stage_id: Optional[UUID] = Query(default=None, description="Фільтр за етапом"),
    status_: Optional[CardStatus] = Query(
        default=None, alias="status", description="Фільтр за статусом картки"
    ),
    limit: int = Query(
        default=20, ge=1, le=100, description="Розмір сторінки (макс. 100)"
    ),
    offset: int = Query(default=0, ge=0, description="Зсув від початку списку"),
    user: CurrentUser = None,
    repos: Repos = None,
) -> CardListResponse:
    require_board(repos, board_id, user)
    all_items = repos.cards.list_for_board(
        board_id, stage_id, status_.value if status_ else None
    )
    page = all_items[offset : offset + limit]
    return CardListResponse(
        items=[CardOut.model_validate(card) for card in page],
        pagination=PaginationMeta(limit=limit, offset=offset, total=len(all_items)),
    )


@router.post(
    "",
    response_model=CardOut,
    status_code=status.HTTP_201_CREATED,
    summary="Створити картку вакансії",
    description="Створює нову картку в зазначеному етапі дошки (FR-007).",
    responses=error_responses(
        "Дошку або етап не знайдено",
        "Порожнє обов'язкове поле або некоректний формат",
        examples={
            404: {
                "board_not_found": {
                    "summary": "Дошку не знайдено",
                    "value": {
                        "error": {
                            "code": "NOT_FOUND",
                            "message": "Дошку не знайдено",
                            "details": [],
                            "request_id": "req_example",
                            "documentation": (
                                "https://github.com/ukma-fin-ssdm-2026/Monkey-Business-project/blob/main/"
                                "docs/api/api-design.md#error-handling"
                            ),
                        }
                    },
                }
            },
            422: {
                "invalid_body": {
                    "summary": "Невалідне тіло запиту",
                    "value": {
                        "error": {
                            "code": "VALIDATION_ERROR",
                            "message": "Запит містить невалідні поля",
                            "details": [
                                {
                                    "field": "company",
                                    "message": "String should have at least 1 character",
                                    "provided_value": "",
                                }
                            ],
                            "request_id": "req_example",
                            "documentation": (
                                "https://github.com/ukma-fin-ssdm-2026/Monkey-Business-project/blob/"
                                "main/docs/api/api-design.md#validation"
                            ),
                        }
                    },
                }
            },
        },
    ),
)
def create_card(
    payload: CardCreate,
    board_id: UUID = Path(
        ..., description="Ідентифікатор дошки, до якої додається картка"
    ),
    user: CandidateOrAdmin = None,
    repos: Repos = None,
) -> CardOut:
    require_board(repos, board_id, user, write=True)
    _require_stage(repos, board_id, payload.stage_id)
    data = payload.model_dump(exclude={"links", "notes"})
    if data.get("vacancy_url") is not None:
        data["vacancy_url"] = str(data["vacancy_url"])
    card = repos.cards.add(
        Card(
            board_id=board_id,
            position_index=repos.cards.count_in_stage(payload.stage_id),
            **data,
        )
    )
    _record_move(repos, card, None, card.stage_id, user)
    for url in payload.links:
        repos.links.add(CardLink(card_id=card.id, url=str(url)))
    for note in payload.notes:
        repos.notes.add(
            CardNote(card_id=card.id, content=note.content, source=note.source.value)
        )
    return CardOut.model_validate(card)


@router.get(
    "/{card_id}",
    response_model=CardOut,
    status_code=status.HTTP_200_OK,
    summary="Отримати картку за ідентифікатором",
    description="Повертає одну картку вакансії з усіма полями (FR-007).",
    responses=error_responses(
        "Картку або дошку не знайдено", "Некоректний ідентифікатор"
    ),
)
def get_card(
    board_id: UUID = Path(..., description="Ідентифікатор дошки"),
    card_id: UUID = Path(..., description="Ідентифікатор картки"),
    user: CurrentUser = None,
    repos: Repos = None,
) -> CardOut:
    require_board(repos, board_id, user)
    return CardOut.model_validate(_require_card(repos, board_id, card_id))


@router.patch(
    "/{card_id}",
    response_model=CardOut,
    status_code=status.HTTP_200_OK,
    summary="Частково оновити картку",
    description=(
        "PATCH, а не PUT: клієнт надсилає лише змінені поля (FR-008). "
        "Також використовується для закриття картки (`status`, FR-006)."
    ),
    responses=error_responses(
        "Картку або дошку не знайдено", "Невалідне значення поля"
    ),
)
def update_card(
    payload: CardUpdate,
    board_id: UUID = Path(..., description="Ідентифікатор дошки"),
    card_id: UUID = Path(..., description="Ідентифікатор картки"),
    user: CandidateOrAdmin = None,
    repos: Repos = None,
) -> CardOut:
    require_board(repos, board_id, user, write=True)
    card = _require_card(repos, board_id, card_id)
    changes = payload.model_dump(exclude_unset=True)
    if changes.get("vacancy_url") is not None:
        changes["vacancy_url"] = str(changes["vacancy_url"])
    if changes.get("status") is not None:
        changes["status"] = changes["status"].value
    # Unset fields are untouched; explicit null clears only nullable fields.
    card = repos.cards.save(replace(card, **changes, updated_at=utcnow()))
    return CardOut.model_validate(card)


@router.delete(
    "/{card_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Видалити картку",
    description=(
        "Видаляє картку остаточно (FR-008). Повторний "
        "виклик — теж 404, а не помилка."
    ),
    responses=error_responses(
        "Картку або дошку не знайдено", "Некоректний ідентифікатор"
    ),
)
def delete_card(
    board_id: UUID = Path(..., description="Ідентифікатор дошки"),
    card_id: UUID = Path(..., description="Ідентифікатор картки"),
    user: CandidateOrAdmin = None,
    repos: Repos = None,
) -> None:
    require_board(repos, board_id, user, write=True)
    _require_card(repos, board_id, card_id)
    repos.cards.delete(card_id)


@router.post(
    "/{card_id}/move",
    response_model=CardOut,
    status_code=status.HTTP_200_OK,
    summary="Перемістити картку між етапами (drag-and-drop)",
    description=(
        "Дія як під-ресурс, а не PATCH основного ресурсу: переміщення "
        "зачіпає позиції інших карток етапу (FR-004, FR-005), тобто це "
        "бізнес-операція, а не проста заміна поля."
    ),
    responses=error_responses(
        "Картку, дошку або етап не знайдено",
        "Некоректний stage_id або position_index",
    ),
)
def move_card(
    payload: CardMove,
    board_id: UUID = Path(..., description="Ідентифікатор дошки"),
    card_id: UUID = Path(..., description="Ідентифікатор картки"),
    user: CandidateOrAdmin = None,
    repos: Repos = None,
) -> CardOut:
    require_board(repos, board_id, user, write=True)
    card = _require_card(repos, board_id, card_id)
    _require_stage(repos, board_id, payload.stage_id)
    # Remove before inserting, including moves within the same stage. This keeps
    # every affected stage contiguous and avoids duplicate position indices.
    destination = [
        item
        for item in repos.cards.list_for_board(board_id, payload.stage_id, None)
        if item.id != card.id
    ]
    position = min(payload.position_index, len(destination))
    moved = replace(
        card, stage_id=payload.stage_id, position_index=position, updated_at=utcnow()
    )
    destination.insert(position, moved)
    affected = [destination]
    if card.stage_id != payload.stage_id:
        affected.append(
            [
                item
                for item in repos.cards.list_for_board(board_id, card.stage_id, None)
                if item.id != card.id
            ]
        )
    for items in affected:
        for index, item in enumerate(items):
            if item.id == card.id or item.position_index != index:
                repos.cards.save(replace(item, position_index=index))
    if card.stage_id != payload.stage_id:
        _record_move(repos, card, card.stage_id, payload.stage_id, user)
    return CardOut.model_validate(moved)
