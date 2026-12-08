"""
Інструмент: Claude
Застосування: Проєктування інтерфейсів репозиторіїв — шару між API та
конкретною базою даних.
Верифікація: Набір методів звірено з усіма зверненнями роутерів і auth.py
до колишнього store.py.

Інтерфейси репозиторіїв.

Роутери та автентифікація залежать лише від цих протоколів і доменних
сутностей (domain.py). Реалізація для PostgreSQL — repositories/sql.py;
щоб перейти на іншу СУБД, достатньо нової реалізації та зміни однієї
функції в db.py.

Використання ШІ: GitHub Copilot — додано протокол DefaultStageRepository та
його підключення до набору репозиторіїв для FR-024.
Claude Code — протокол ReminderRepository для нагадувань (FR-016);
верифікація: tests/test_reminder_repository.py.
Claude Code — протокол CardMoveRepository для історії переміщень (US-006).
Claude Code — протоколи SupportTicketRepository і TicketMessageRepository (FR-025).
Використання ШІ: GitHub Copilot — додано контракт запиту карток за дошкою й
діапазоном `created_at` для аналітичної когорти (FR-019–FR-021).
Верифікація: Звірив сигнатуру `list_created_between` з SQL-реалізацією та
викликом аналітичного роутера.
Використання ШІ: Copilot — додано протокол пагінованого списку користувачів
для FR-023.
Верифікація: У Swagger UI перевірив, що список повертається сторінками в
стабільному порядку, а загальна кількість і offset узгоджені між сторінками.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional, Protocol, TypeVar
from uuid import UUID

from ..domain import (
    Board,
    BoardMentor,
    Card,
    CardLink,
    CardMoveRecord,
    CardNote,
    Comment,
    DefaultStage,
    DueReminder,
    ReminderLog,
    Stage,
    SupportTicket,
    TicketMessage,
    User,
)

E = TypeVar("E")


class Repository(Protocol[E]):
    def add(self, entity: E) -> E: ...

    def get(self, entity_id: UUID) -> Optional[E]: ...

    def save(self, entity: E) -> E: ...

    def delete(self, entity_id: UUID) -> None: ...


class UserRepository(Repository[User], Protocol):
    def get_by_email(self, email: str) -> Optional[User]: ...

    def get_for_update(self, user_id: UUID) -> Optional[User]: ...

    def list_users(self, *, limit: int, offset: int) -> tuple[list[User], int]: ...


class LoginAttemptRepository(Protocol):
    """Лічильник невдалих входів; кожна зміна фіксується одразу, поза
    транзакцією запиту."""

    def register_attempt(
        self, user_id: UUID, *, lock_at: int, lock_until: datetime
    ) -> int:
        """Атомарно збільшує лічильник і повертає номер спроби; на lock_at-й
        спробі встановлює locked_until."""
        ...

    def reset(self, user_id: UUID) -> None: ...


class BoardRepository(Repository[Board], Protocol):
    def mentor_has_access(self, board_id: UUID, mentor_id: UUID) -> bool: ...

    def list_for_user(self, user_id: UUID) -> list[Board]: ...


class StageRepository(Repository[Stage], Protocol):
    def list_for_board(self, board_id: UUID) -> list[Stage]: ...

    def has_cards(self, stage_id: UUID) -> bool: ...


class DefaultStageRepository(Protocol):
    def list(self) -> list[DefaultStage]: ...

    def replace(self, stages: list[DefaultStage]) -> list[DefaultStage]: ...


class CardRepository(Repository[Card], Protocol):
    def list_for_board(
        self, board_id: UUID, stage_id: Optional[UUID], status: Optional[str]
    ) -> list[Card]: ...

    def count_in_stage(self, stage_id: UUID) -> int: ...

    def list_created_between(
        self, board_id: UUID, start: datetime, end: datetime
    ) -> list[Card]: ...


class CardLinkRepository(Repository[CardLink], Protocol):
    def list_for_card(self, card_id: UUID) -> list[CardLink]: ...


class CardNoteRepository(Repository[CardNote], Protocol):
    def list_for_card(self, card_id: UUID) -> list[CardNote]: ...


class BoardMentorRepository(Repository[BoardMentor], Protocol):
    def get_by_token(
        self, token: str, *, for_update: bool = False
    ) -> Optional[BoardMentor]: ...

    def get_by_board_and_mentor(
        self, board_id: UUID, mentor_id: UUID, *, for_update: bool = False
    ) -> Optional[BoardMentor]: ...

    def list_for_board(self, board_id: UUID) -> list[BoardMentor]: ...

    def list_for_mentor(self, mentor_id: UUID) -> list[BoardMentor]: ...


class CommentRepository(Repository[Comment], Protocol):
    def list_for_card(self, card_id: UUID) -> list[Comment]: ...


class CardMoveRepository(Protocol):
    def add(self, entry: CardMoveRecord) -> CardMoveRecord: ...

    def list_for_board(self, board_id: UUID) -> list[CardMoveRecord]: ...


class SupportTicketRepository(Repository[SupportTicket], Protocol):
    def list(
        self, author_id: Optional[UUID], status: Optional[str]
    ) -> list[SupportTicket]:
        """Звернення від нових до старих; фільтри необов'язкові."""
        ...


class TicketMessageRepository(Protocol):
    def add(self, message: TicketMessage) -> TicketMessage: ...

    def list_for_ticket(self, ticket_id: UUID) -> list[TicketMessage]: ...


class ReminderRepository(Protocol):
    def list_due(self, now: datetime, window: timedelta) -> list[DueReminder]: ...

    def record(self, entry: ReminderLog) -> ReminderLog:
        """Створює запис або оновлює статус спроби для (картка, дедлайн, канал)."""
        ...


@dataclass(frozen=True)
class Repositories:
    """Набір репозиторіїв, що працюють в одній транзакції запиту."""

    users: UserRepository
    boards: BoardRepository
    stages: StageRepository
    cards: CardRepository
    links: CardLinkRepository
    notes: CardNoteRepository
    mentors: Optional[BoardMentorRepository] = None
    comments: Optional[CommentRepository] = None
    default_stages: Optional[DefaultStageRepository] = None
    reminders: Optional[ReminderRepository] = None
    card_moves: Optional[CardMoveRepository] = None
    support_tickets: Optional[SupportTicketRepository] = None
    ticket_messages: Optional[TicketMessageRepository] = None
