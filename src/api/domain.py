"""
Інструмент: Claude
Застосування: Виділення доменних сутностей, якими обмінюються роутери та шар
репозиторіїв, замість словників in-memory сховища.
Верифікація: Поля звірено з data-model.md та Pydantic-схемами в schemas.py.

Використання ШІ: Claude Code — додано ReminderLog і DueReminder для нагадувань
про дедлайн (FR-016). Верифікація: тести tests/test_reminder_repository.py.
Claude Code — CardMoveRecord для історії переміщень карток (US-006);
верифікація: tests/test_card_moves.py.
Claude Code — SupportTicket і TicketMessage для звернень у підтримку (FR-025);
верифікація: tests/test_support.py.

Доменні сутності — прості dataclass без залежності від бази даних чи ORM.
Роутери та автентифікація працюють лише з ними, тому заміна сховища не
змінює код API.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID, uuid4


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(kw_only=True)
class User:
    email: str
    password_hash: str
    role: str
    is_active: bool = True
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=utcnow)
    failed_login_attempts: int = 0
    locked_until: Optional[datetime] = None


@dataclass(kw_only=True)
class Board:
    owner_id: UUID
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=utcnow)


@dataclass(kw_only=True)
class Stage:
    board_id: UUID
    name: str
    order_index: int
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=utcnow)


@dataclass(kw_only=True)
class DefaultStage:
    name: str
    order_index: int
    id: UUID = field(default_factory=uuid4)


@dataclass(kw_only=True)
class Card:
    board_id: UUID
    stage_id: UUID
    company: str
    position: str
    position_index: int
    vacancy_url: Optional[str] = None
    requirements_text: Optional[str] = None
    deadline: Optional[datetime] = None
    notifications_enabled: bool = True
    status: str = "active"
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=utcnow)
    updated_at: Optional[datetime] = None

    def __post_init__(self) -> None:
        if self.updated_at is None:
            self.updated_at = self.created_at


@dataclass(kw_only=True)
class CardLink:
    card_id: UUID
    url: str
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=utcnow)


@dataclass(kw_only=True)
class CardNote:
    card_id: UUID
    content: str
    source: str
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=utcnow)
    updated_at: Optional[datetime] = None

    def __post_init__(self) -> None:
        if self.updated_at is None:
            self.updated_at = self.created_at


@dataclass(kw_only=True)
class BoardMentor:
    board_id: UUID
    mentor_id: UUID
    invite_token: str
    status: str = "pending"
    invited_at: datetime = field(default_factory=utcnow)
    accepted_at: Optional[datetime] = None
    id: UUID = field(default_factory=uuid4)


@dataclass(kw_only=True)
class Comment:
    card_id: UUID
    author_id: UUID
    content: str
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=utcnow)


@dataclass(kw_only=True)
class ReminderLog:
    """Спроба надіслати нагадування і її статус sent/failed (FR-016, REL-3).

    `deadline` — значення дедлайну, на яке надіслано нагадування: після зміни
    дедлайну картка отримає нове нагадування, а повторний запуск планувальника
    для того самого дедлайну листа не дублює.
    """

    card_id: UUID
    deadline: datetime
    channel: str = "email"
    status: str = "sent"
    id: UUID = field(default_factory=uuid4)
    sent_at: datetime = field(default_factory=utcnow)


@dataclass(frozen=True)
class DueReminder:
    """Картка, для якої настав час нагадування, і адреса власника дошки."""

    card: Card
    recipient_email: str


@dataclass(kw_only=True)
class CardMoveRecord:
    """Перехід картки між етапами (US-006, база для аналітики FR-019–FR-021).

    `from_stage_id` порожній для першого запису, коли картку створено на
    етапі `to_stage_id`. Посилання на етапи й автора стають порожніми, якщо
    етап або користувача видалено, але сам перехід лишається в історії.
    """

    card_id: UUID
    board_id: UUID
    from_stage_id: Optional[UUID]
    to_stage_id: Optional[UUID]
    moved_by: Optional[UUID] = None
    id: UUID = field(default_factory=uuid4)
    moved_at: datetime = field(default_factory=utcnow)


@dataclass(kw_only=True)
class SupportTicket:
    """Звернення в підтримку (FR-025, US-001).

    Статуси: open («Відкрите»), in_progress («В роботі»), closed («Закрите»).
    Текст звернення зберігається першим повідомленням у ticket_messages.
    """

    author_id: UUID
    subject: str
    status: str = "open"
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=utcnow)


@dataclass(kw_only=True)
class TicketMessage:
    """Повідомлення в листуванні звернення: від автора або адміністратора."""

    ticket_id: UUID
    sender_id: UUID
    content: str
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=utcnow)
