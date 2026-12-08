"""
Інструмент: Claude Code
Застосування: Звернення в підтримку (FR-025, US-001, PERF-3): кандидат або
ментор створює звернення з темою й текстом і бачить «Мої звернення»;
адміністратор бачить усі звернення з фільтром за статусом, відповідає й
змінює статус. Перша відповідь адміністратора переводить «Відкрите» у
«В роботі».
Верифікація: tests/test_support.py (доступ за ролями, валідація, зміна
статусів, листування); OpenAPI перевірено через Swagger UI локально.

Ресурс: Support tickets (`/support/tickets`). Чужі звернення для
користувача, який не є їх автором, відповідають 404, а не 403, щоб не
розкривати їх існування.
"""

from __future__ import annotations

from typing import Annotated, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status

from ..auth import CurrentUser, require_roles
from ..db import Repos
from ..domain import SupportTicket, TicketMessage, User
from ..errors import ConflictError, NotFoundError, error_responses
from ..repositories.base import Repositories
from ..schemas import (
    SupportTicketCreate,
    SupportTicketDetail,
    SupportTicketOut,
    SupportTicketStatusUpdate,
    TicketMessageCreate,
    TicketMessageOut,
    TicketStatus,
    UserRole,
)

router = APIRouter(prefix="/support/tickets", tags=["Support"])
Requester = Annotated[User, Depends(require_roles(UserRole.candidate, UserRole.mentor))]
Admin = Annotated[User, Depends(require_roles(UserRole.admin))]


def _responses_without_404(invalid: str) -> dict:
    responses = error_responses("—", invalid)
    responses.pop(404)
    return responses


def _email(repos: Repositories, user_id: UUID) -> tuple[str, Optional[UserRole]]:
    user = repos.users.get(user_id)
    if user is None:
        return "Видалений користувач", None
    return user.email, UserRole(user.role)


def _ticket_out(repos: Repositories, ticket: SupportTicket) -> SupportTicketOut:
    email, _ = _email(repos, ticket.author_id)
    return SupportTicketOut(
        id=ticket.id,
        author_id=ticket.author_id,
        author_email=email,
        subject=ticket.subject,
        status=TicketStatus(ticket.status),
        created_at=ticket.created_at,
    )


def _message_out(repos: Repositories, message: TicketMessage) -> TicketMessageOut:
    email, role = _email(repos, message.sender_id)
    return TicketMessageOut(
        id=message.id,
        ticket_id=message.ticket_id,
        sender_id=message.sender_id,
        sender_email=email,
        sender_role=role,
        content=message.content,
        created_at=message.created_at,
    )


def _detail(repos: Repositories, ticket: SupportTicket) -> SupportTicketDetail:
    return SupportTicketDetail(
        **_ticket_out(repos, ticket).model_dump(),
        messages=[
            _message_out(repos, m)
            for m in repos.ticket_messages.list_for_ticket(ticket.id)
        ],
    )


def _require_ticket(repos: Repositories, ticket_id: UUID, user: User) -> SupportTicket:
    ticket = repos.support_tickets.get(ticket_id)
    if ticket is None or (
        user.role != UserRole.admin.value and ticket.author_id != user.id
    ):
        raise NotFoundError(f"Звернення {ticket_id} не знайдено")
    return ticket


@router.post(
    "",
    response_model=SupportTicketDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Надіслати звернення в підтримку",
    description=(
        "Кандидат або ментор створює звернення з темою й текстом (FR-025). "
        "Звернення отримує статус «Відкрите», а текст стає першим "
        "повідомленням листування. Порожні тема чи текст дають 422."
    ),
    responses=_responses_without_404("Порожня тема або текст звернення"),
)
def create_ticket(
    payload: SupportTicketCreate,
    user: Requester = None,
    repos: Repos = None,
) -> SupportTicketDetail:
    ticket = repos.support_tickets.add(
        SupportTicket(author_id=user.id, subject=payload.subject)
    )
    repos.ticket_messages.add(
        TicketMessage(ticket_id=ticket.id, sender_id=user.id, content=payload.message)
    )
    return _detail(repos, ticket)


@router.get(
    "",
    response_model=list[SupportTicketOut],
    status_code=status.HTTP_200_OK,
    summary="Список звернень",
    description=(
        "Адміністратор бачить усі звернення, кандидат і ментор — лише власні "
        "(«Мої звернення»). Необов'язковий фільтр за статусом. Новіші "
        "звернення першими. Сторінка адміністратора опитує цей ендпоінт, "
        "тож нове звернення з'являється без перезавантаження (PERF-3)."
    ),
    responses=_responses_without_404("Невідомий статус"),
)
def list_tickets(
    status_: Optional[TicketStatus] = Query(
        default=None, alias="status", description="Фільтр за статусом"
    ),
    user: CurrentUser = None,
    repos: Repos = None,
) -> list[SupportTicketOut]:
    author_id = None if user.role == UserRole.admin.value else user.id
    tickets = repos.support_tickets.list(author_id, status_.value if status_ else None)
    return [_ticket_out(repos, ticket) for ticket in tickets]


@router.get(
    "/{ticket_id}",
    response_model=SupportTicketDetail,
    status_code=status.HTTP_200_OK,
    summary="Звернення з листуванням",
    description=(
        "Повертає звернення, його статус і всі повідомлення. Доступно автору "
        "звернення та адміністратору; для інших користувачів — 404."
    ),
    responses=error_responses("Звернення не знайдено"),
)
def get_ticket(
    ticket_id: UUID = Path(..., description="Ідентифікатор звернення"),
    user: CurrentUser = None,
    repos: Repos = None,
) -> SupportTicketDetail:
    return _detail(repos, _require_ticket(repos, ticket_id, user))


@router.post(
    "/{ticket_id}/messages",
    response_model=SupportTicketDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Відповісти у зверненні",
    description=(
        "Додає повідомлення в листування. Відповідати можуть адміністратор "
        "і автор звернення. Відповідь адміністратора на «Відкрите» звернення "
        "змінює статус на «В роботі». У закрите звернення писати не можна (409)."
    ),
    responses=error_responses(
        "Звернення не знайдено",
        "Порожній текст повідомлення",
        conflict="Звернення закрите, нові повідомлення не приймаються",
    ),
)
def add_message(
    payload: TicketMessageCreate,
    ticket_id: UUID = Path(..., description="Ідентифікатор звернення"),
    user: CurrentUser = None,
    repos: Repos = None,
) -> SupportTicketDetail:
    ticket = _require_ticket(repos, ticket_id, user)
    if ticket.status == TicketStatus.closed.value:
        raise ConflictError("Звернення закрите, нові повідомлення не приймаються")
    repos.ticket_messages.add(
        TicketMessage(ticket_id=ticket.id, sender_id=user.id, content=payload.content)
    )
    if user.role == UserRole.admin.value and ticket.status == TicketStatus.open.value:
        ticket.status = TicketStatus.in_progress.value
        repos.support_tickets.save(ticket)
    return _detail(repos, ticket)


@router.patch(
    "/{ticket_id}",
    response_model=SupportTicketDetail,
    status_code=status.HTTP_200_OK,
    summary="Змінити статус звернення",
    description=(
        "Адміністратор змінює статус: «Відкрите», «В роботі» або «Закрите». "
        "Закрите звернення зникає з фільтра «Відкрите»."
    ),
    responses=error_responses("Звернення не знайдено", "Невідомий статус"),
)
def update_ticket_status(
    payload: SupportTicketStatusUpdate,
    ticket_id: UUID = Path(..., description="Ідентифікатор звернення"),
    user: Admin = None,
    repos: Repos = None,
) -> SupportTicketDetail:
    ticket = _require_ticket(repos, ticket_id, user)
    ticket.status = payload.status.value
    repos.support_tickets.save(ticket)
    return _detail(repos, ticket)
