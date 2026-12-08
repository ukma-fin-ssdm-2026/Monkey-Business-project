"""
Інструмент: Claude
Застосування: Реалізація інтерфейсів репозиторіїв для PostgreSQL на SQLAlchemy 2.0
та опис таблиць за моделлю даних.
Верифікація: Схему звірено з data-model.md; CRUD-операції перевірено через
API проти PostgreSQL у Docker Compose.
Використання ШІ: Copilot — додано SQL-запит пагінованого списку користувачів
з детермінованим сортуванням для FR-023.
Верифікація: Через адмінський список у Swagger UI перевірив порядок email,
перехід до наступної сторінки та правильну загальну кількість користувачів.

Реалізація репозиторіїв на SQLAlchemy.

Таблиці відповідають data-model.md. Типи колонок переносні (Uuid, DateTime з
часовою зоною, Enum як VARCHAR + CHECK), тож модуль не залежить від
специфічних типів PostgreSQL. Запити будуються через ORM і завжди
параметризовані (ризик R3 у threat-model.md).

Доповнення Лаб06: Codex — регресійні тести та виправлення виявленого дефекту.

Використання ШІ: GitHub Copilot — додано SQL-модель і транзакційну заміну
глобального набору стандартних етапів (FR-024).
Верифікація: Вручну зберіг змінений набір у налаштуваннях і перевірив, що
після реєстрації кандидата він з'явився на новій дошці.

Використання ШІ: Claude Code — таблиця reminder_log і SqlReminderRepository
для нагадувань про дедлайн (FR-016). Верифікація: tests/test_reminder_repository.py
(SQLite в пам'яті), міграція 0006.
Claude Code — таблиця card_moves і SqlCardMoveRepository (історія переміщень
карток, US-006). Верифікація: tests/test_card_moves.py, міграція 0007.
Claude Code — таблиці support_tickets і ticket_messages та їх репозиторії
(FR-025). Верифікація: tests/test_support.py, міграція 0009.

Використання ШІ: GitHub Copilot — додано фільтрацію карток за включним UTC
діапазоном створення та індекс для аналітичної когорти (FR-019–FR-021).
Верифікація: У PostgreSQL звірив результати вибірки для дат на межах діапазону
та переконався, що план запиту може використовувати індекс дошки й дати.
"""

from __future__ import annotations

from dataclasses import asdict, fields
from datetime import datetime, timedelta
from typing import Generic, Optional, TypeVar
from uuid import UUID

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    CheckConstraint,
    case,
    delete,
    exists,
    func,
    or_,
    select,
    update,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    sessionmaker,
)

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
from .base import Repositories


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {datetime: DateTime(timezone=True)}


def _enum(name: str, *values: str) -> Enum:
    # VARCHAR + CHECK instead of a native PostgreSQL enum type: adding a value
    # is a plain migration and the schema stays portable to other databases.
    return Enum(
        *values, name=name, native_enum=False, create_constraint=True, length=20
    )


class UserRow(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(
        _enum("user_role", "candidate", "mentor", "admin")
    )
    is_active: Mapped[bool]
    created_at: Mapped[datetime]
    failed_login_attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    locked_until: Mapped[Optional[datetime]]


class BoardRow(Base):
    __tablename__ = "boards"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    owner_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    created_at: Mapped[datetime]


class StageRow(Base):
    __tablename__ = "stages"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    board_id: Mapped[UUID] = mapped_column(
        ForeignKey("boards.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    order_index: Mapped[int]
    created_at: Mapped[datetime]


class DefaultStageRow(Base):
    __tablename__ = "default_stages"
    __table_args__ = (
        Index("ix_default_stages_order_index", "order_index"),
        UniqueConstraint("name", name="uq_default_stages_name"),
        CheckConstraint("trim(name) <> ''", name="ck_default_stages_name"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    order_index: Mapped[int]


class CardRow(Base):
    __tablename__ = "cards"
    __table_args__ = (
        Index(
            "ix_cards_board_stage_position", "board_id", "stage_id", "position_index"
        ),
        Index("ix_cards_board_created_at", "board_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    board_id: Mapped[UUID] = mapped_column(ForeignKey("boards.id", ondelete="CASCADE"))
    stage_id: Mapped[UUID] = mapped_column(
        ForeignKey("stages.id", ondelete="RESTRICT"), index=True
    )
    company: Mapped[str] = mapped_column(String(200))
    position: Mapped[str] = mapped_column(String(200))
    vacancy_url: Mapped[Optional[str]] = mapped_column(String(2048))
    requirements_text: Mapped[Optional[str]] = mapped_column(Text)
    deadline: Mapped[Optional[datetime]]
    notifications_enabled: Mapped[bool]
    status: Mapped[str] = mapped_column(
        _enum("card_status", "active", "rejected", "offer_accepted")
    )
    position_index: Mapped[int]
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]


class CardLinkRow(Base):
    __tablename__ = "card_links"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    card_id: Mapped[UUID] = mapped_column(
        ForeignKey("cards.id", ondelete="CASCADE"), index=True
    )
    url: Mapped[str] = mapped_column(String(2048))
    created_at: Mapped[datetime]


class CardNoteRow(Base):
    __tablename__ = "card_notes"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    card_id: Mapped[UUID] = mapped_column(
        ForeignKey("cards.id", ondelete="CASCADE"), index=True
    )
    content: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(
        _enum("note_source", "candidate", "recruiter", "ai")
    )
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]


class BoardMentorRow(Base):
    __tablename__ = "board_mentors"
    __table_args__ = (UniqueConstraint("board_id", "mentor_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    board_id: Mapped[UUID] = mapped_column(ForeignKey("boards.id", ondelete="CASCADE"))
    mentor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    invite_token: Mapped[str] = mapped_column(String(255), unique=True)
    status: Mapped[str] = mapped_column(
        _enum("mentor_status", "pending", "accepted", "revoked")
    )
    invited_at: Mapped[datetime]
    accepted_at: Mapped[Optional[datetime]]


class CommentRow(Base):
    __tablename__ = "comments"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    card_id: Mapped[UUID] = mapped_column(
        ForeignKey("cards.id", ondelete="CASCADE"), index=True
    )
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime]


class CardMoveRow(Base):
    __tablename__ = "card_moves"
    __table_args__ = (Index("ix_card_moves_board_moved_at", "board_id", "moved_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    card_id: Mapped[UUID] = mapped_column(
        ForeignKey("cards.id", ondelete="CASCADE"), index=True
    )
    board_id: Mapped[UUID] = mapped_column(ForeignKey("boards.id", ondelete="CASCADE"))
    from_stage_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("stages.id", ondelete="SET NULL")
    )
    to_stage_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("stages.id", ondelete="SET NULL")
    )
    moved_by: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    moved_at: Mapped[datetime]


class SupportTicketRow(Base):
    __tablename__ = "support_tickets"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    author_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    subject: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(
        _enum("ticket_status", "open", "in_progress", "closed"), index=True
    )
    created_at: Mapped[datetime]


class TicketMessageRow(Base):
    __tablename__ = "ticket_messages"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    ticket_id: Mapped[UUID] = mapped_column(
        ForeignKey("support_tickets.id", ondelete="CASCADE"), index=True
    )
    sender_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime]


class ReminderLogRow(Base):
    __tablename__ = "reminder_log"
    __table_args__ = (UniqueConstraint("card_id", "deadline", "channel"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    card_id: Mapped[UUID] = mapped_column(
        ForeignKey("cards.id", ondelete="CASCADE"), index=True
    )
    deadline: Mapped[datetime]
    channel: Mapped[str] = mapped_column(_enum("reminder_channel", "in_app", "email"))
    status: Mapped[str] = mapped_column(_enum("reminder_status", "sent", "failed"))
    sent_at: Mapped[datetime]


E = TypeVar("E")


class _SqlRepository(Generic[E]):
    # Row columns are named exactly like the domain dataclass fields,
    # so rows and entities convert field by field.
    row_type: type[Base]
    entity_type: type[E]

    def __init__(self, session: Session) -> None:
        self._session = session

    def _to_entity(self, row: Base) -> E:
        return self.entity_type(
            **{f.name: getattr(row, f.name) for f in fields(self.entity_type)}
        )

    def add(self, entity: E) -> E:
        self._session.add(self.row_type(**asdict(entity)))
        # Flush right away so inserts reach the database in call order and
        # foreign keys between rows added in one request are satisfied.
        self._session.flush()
        return entity

    def get(self, entity_id: UUID) -> Optional[E]:
        row = self._session.get(self.row_type, entity_id)
        return None if row is None else self._to_entity(row)

    def save(self, entity: E) -> E:
        self._session.merge(self.row_type(**asdict(entity)))
        self._session.flush()
        return entity

    def delete(self, entity_id: UUID) -> None:
        self._session.execute(
            delete(self.row_type).where(self.row_type.id == entity_id)
        )


class SqlUserRepository(_SqlRepository[User]):
    row_type = UserRow
    entity_type = User

    def get_by_email(self, email: str) -> Optional[User]:
        row = self._session.scalar(select(UserRow).where(UserRow.email == email))
        return None if row is None else self._to_entity(row)

    def list_users(self, *, limit: int, offset: int) -> tuple[list[User], int]:
        rows = self._session.scalars(
            select(UserRow)
            .order_by(UserRow.email, UserRow.id)
            .limit(limit)
            .offset(offset)
        )
        total = self._session.scalar(select(func.count()).select_from(UserRow)) or 0
        return [self._to_entity(row) for row in rows], total

    def get_for_update(self, user_id: UUID) -> Optional[User]:
        # Serialize activation across invitations for the same account.
        row = self._session.scalar(
            select(UserRow)
            .where(UserRow.id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return None if row is None else self._to_entity(row)


class SqlLoginAttemptRepository:
    """Лічильник входів у власних транзакціях.

    Транзакція запиту відкочується на 401/403, тож запис через неї зник би
    разом із відповіддю. Кожен метод фіксує зміну одразу.
    """

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def register_attempt(
        self, user_id: UUID, *, lock_at: int, lock_until: datetime
    ) -> int:
        # One UPDATE: the row lock makes parallel attempts get distinct
        # numbers, and the lock is set in the same statement that reaches
        # the limit, so the counter never sits at the limit without it.
        attempts = UserRow.failed_login_attempts + 1
        with self._session_factory.begin() as session:
            return session.execute(
                update(UserRow)
                .where(UserRow.id == user_id)
                .values(
                    failed_login_attempts=attempts,
                    locked_until=case(
                        (attempts >= lock_at, lock_until),
                        else_=UserRow.locked_until,
                    ),
                )
                .returning(UserRow.failed_login_attempts)
            ).scalar_one()

    def reset(self, user_id: UUID) -> None:
        with self._session_factory.begin() as session:
            session.execute(
                update(UserRow)
                .where(UserRow.id == user_id)
                .values(failed_login_attempts=0, locked_until=None)
            )


class SqlBoardRepository(_SqlRepository[Board]):
    row_type = BoardRow
    entity_type = Board

    def mentor_has_access(self, board_id: UUID, mentor_id: UUID) -> bool:
        return bool(
            self._session.scalar(
                select(
                    exists().where(
                        BoardMentorRow.board_id == board_id,
                        BoardMentorRow.mentor_id == mentor_id,
                        BoardMentorRow.status == "accepted",
                    )
                )
            )
        )

    def list_for_user(self, user_id: UUID) -> list[Board]:
        # Own boards plus boards shared with the user via an accepted invitation.
        rows = self._session.scalars(
            select(BoardRow)
            .where(
                or_(
                    BoardRow.owner_id == user_id,
                    exists().where(
                        BoardMentorRow.board_id == BoardRow.id,
                        BoardMentorRow.mentor_id == user_id,
                        BoardMentorRow.status == "accepted",
                    ),
                )
            )
            .order_by(BoardRow.created_at)
        )
        return [self._to_entity(row) for row in rows]


class SqlStageRepository(_SqlRepository[Stage]):
    row_type = StageRow
    entity_type = Stage

    def list_for_board(self, board_id: UUID) -> list[Stage]:
        rows = self._session.scalars(
            select(StageRow)
            .where(StageRow.board_id == board_id)
            .order_by(StageRow.order_index, StageRow.created_at)
        )
        return [self._to_entity(row) for row in rows]

    def has_cards(self, stage_id: UUID) -> bool:
        return bool(
            self._session.scalar(select(exists().where(CardRow.stage_id == stage_id)))
        )


class SqlDefaultStageRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list(self) -> list[DefaultStage]:
        rows = self._session.scalars(
            select(DefaultStageRow).order_by(
                DefaultStageRow.order_index, DefaultStageRow.id
            )
        )
        return [
            DefaultStage(id=row.id, name=row.name, order_index=row.order_index)
            for row in rows
        ]

    def replace(self, stages: list[DefaultStage]) -> list[DefaultStage]:
        names = [stage.name.strip() for stage in stages]
        if any(not name or len(name) > 100 for name in names):
            raise ValueError("Некоректна назва стандартного етапу")
        if len(set(names)) != len(names):
            raise ValueError("Назви стандартних етапів не можуть повторюватись")

        self._session.execute(delete(DefaultStageRow))
        result: list[DefaultStage] = []
        for stage in sorted(stages, key=lambda item: item.order_index):
            saved = DefaultStage(
                id=stage.id,
                name=stage.name.strip(),
                order_index=stage.order_index,
            )
            self._session.add(
                DefaultStageRow(
                    id=saved.id,
                    name=saved.name,
                    order_index=saved.order_index,
                )
            )
            result.append(saved)
        self._session.flush()
        return sorted(result, key=lambda item: item.order_index)


class SqlCardRepository(_SqlRepository[Card]):
    row_type = CardRow
    entity_type = Card

    def list_for_board(
        self, board_id: UUID, stage_id: Optional[UUID], status: Optional[str]
    ) -> list[Card]:
        query = select(CardRow).where(CardRow.board_id == board_id)
        if stage_id is not None:
            query = query.where(CardRow.stage_id == stage_id)
        if status is not None:
            query = query.where(CardRow.status == status)
        rows = self._session.scalars(
            query.order_by(CardRow.position_index, CardRow.created_at)
        )
        return [self._to_entity(row) for row in rows]

    def count_in_stage(self, stage_id: UUID) -> int:
        return self._session.scalar(
            select(func.count())
            .select_from(CardRow)
            .where(CardRow.stage_id == stage_id)
        )

    def list_created_between(
        self, board_id: UUID, start: datetime, end: datetime
    ) -> list[Card]:
        rows = self._session.scalars(
            select(CardRow)
            .where(
                CardRow.board_id == board_id,
                CardRow.created_at >= start,
                CardRow.created_at < end,
            )
            .order_by(CardRow.created_at, CardRow.id)
        )
        return [self._to_entity(row) for row in rows]


class SqlCardLinkRepository(_SqlRepository[CardLink]):
    row_type = CardLinkRow
    entity_type = CardLink

    def list_for_card(self, card_id: UUID) -> list[CardLink]:
        rows = self._session.scalars(
            select(CardLinkRow)
            .where(CardLinkRow.card_id == card_id)
            .order_by(CardLinkRow.created_at)
        )
        return [self._to_entity(row) for row in rows]


class SqlCardNoteRepository(_SqlRepository[CardNote]):
    row_type = CardNoteRow
    entity_type = CardNote

    def list_for_card(self, card_id: UUID) -> list[CardNote]:
        rows = self._session.scalars(
            select(CardNoteRow)
            .where(CardNoteRow.card_id == card_id)
            .order_by(CardNoteRow.created_at)
        )
        return [self._to_entity(row) for row in rows]


class SqlBoardMentorRepository(_SqlRepository[BoardMentor]):
    row_type = BoardMentorRow
    entity_type = BoardMentor

    def get_by_token(
        self, token: str, *, for_update: bool = False
    ) -> Optional[BoardMentor]:
        query = select(BoardMentorRow).where(BoardMentorRow.invite_token == token)
        if for_update:
            query = query.with_for_update().execution_options(populate_existing=True)
        row = self._session.scalar(query)
        return None if row is None else self._to_entity(row)

    def get_by_board_and_mentor(
        self, board_id: UUID, mentor_id: UUID, *, for_update: bool = False
    ) -> Optional[BoardMentor]:
        query = select(BoardMentorRow).where(
            BoardMentorRow.board_id == board_id,
            BoardMentorRow.mentor_id == mentor_id,
        )
        if for_update:
            query = query.with_for_update().execution_options(populate_existing=True)
        row = self._session.scalar(query)
        return None if row is None else self._to_entity(row)

    def list_for_board(self, board_id: UUID) -> list[BoardMentor]:
        rows = self._session.scalars(
            select(BoardMentorRow)
            .where(BoardMentorRow.board_id == board_id)
            .order_by(BoardMentorRow.invited_at)
        )
        return [self._to_entity(row) for row in rows]

    def list_for_mentor(self, mentor_id: UUID) -> list[BoardMentor]:
        rows = self._session.scalars(
            select(BoardMentorRow)
            .where(BoardMentorRow.mentor_id == mentor_id)
            .order_by(BoardMentorRow.invited_at)
        )
        return [self._to_entity(row) for row in rows]


class SqlCommentRepository(_SqlRepository[Comment]):
    row_type = CommentRow
    entity_type = Comment

    def list_for_card(self, card_id: UUID) -> list[Comment]:
        rows = self._session.scalars(
            select(CommentRow)
            .where(CommentRow.card_id == card_id)
            .order_by(CommentRow.created_at)
        )
        return [self._to_entity(row) for row in rows]


class SqlCardMoveRepository(_SqlRepository[CardMoveRecord]):
    row_type = CardMoveRow
    entity_type = CardMoveRecord

    def list_for_board(self, board_id: UUID) -> list[CardMoveRecord]:
        rows = self._session.scalars(
            select(CardMoveRow)
            .where(CardMoveRow.board_id == board_id)
            .order_by(CardMoveRow.moved_at)
        )
        return [self._to_entity(row) for row in rows]


class SqlSupportTicketRepository(_SqlRepository[SupportTicket]):
    row_type = SupportTicketRow
    entity_type = SupportTicket

    def list(
        self, author_id: Optional[UUID], status: Optional[str]
    ) -> list[SupportTicket]:
        query = select(SupportTicketRow)
        if author_id is not None:
            query = query.where(SupportTicketRow.author_id == author_id)
        if status is not None:
            query = query.where(SupportTicketRow.status == status)
        rows = self._session.scalars(
            query.order_by(SupportTicketRow.created_at.desc(), SupportTicketRow.id)
        )
        return [self._to_entity(row) for row in rows]


class SqlTicketMessageRepository(_SqlRepository[TicketMessage]):
    row_type = TicketMessageRow
    entity_type = TicketMessage

    def list_for_ticket(self, ticket_id: UUID) -> list[TicketMessage]:
        rows = self._session.scalars(
            select(TicketMessageRow)
            .where(TicketMessageRow.ticket_id == ticket_id)
            .order_by(TicketMessageRow.created_at, TicketMessageRow.id)
        )
        return [self._to_entity(row) for row in rows]


class SqlReminderRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_due(self, now: datetime, window: timedelta) -> list[DueReminder]:
        """Активні картки з увімкненими сповіщеннями, дедлайн яких настане
        протягом `window`, і для яких лист на цей дедлайн ще не надсилали."""

        already_sent = exists().where(
            ReminderLogRow.card_id == CardRow.id,
            ReminderLogRow.deadline == CardRow.deadline,
            ReminderLogRow.channel == "email",
            ReminderLogRow.status == "sent",
        )
        rows = self._session.execute(
            select(CardRow, UserRow.email)
            .join(BoardRow, BoardRow.id == CardRow.board_id)
            .join(UserRow, UserRow.id == BoardRow.owner_id)
            .where(
                CardRow.status == "active",
                CardRow.notifications_enabled.is_(True),
                CardRow.deadline.is_not(None),
                CardRow.deadline > now,
                CardRow.deadline <= now + window,
                UserRow.is_active.is_(True),
                ~already_sent,
            )
            .order_by(CardRow.deadline)
        ).all()
        card_fields = [f.name for f in fields(Card)]
        return [
            DueReminder(
                card=Card(**{name: getattr(card, name) for name in card_fields}),
                recipient_email=email,
            )
            for card, email in rows
        ]

    def record(self, entry: ReminderLog) -> ReminderLog:
        existing = self._session.scalar(
            select(ReminderLogRow).where(
                ReminderLogRow.card_id == entry.card_id,
                ReminderLogRow.deadline == entry.deadline,
                ReminderLogRow.channel == entry.channel,
            )
        )
        if existing is None:
            self._session.add(ReminderLogRow(**asdict(entry)))
        else:
            existing.status = entry.status
            existing.sent_at = entry.sent_at
        self._session.flush()
        return entry


def build_repositories(session: Session) -> Repositories:
    return Repositories(
        users=SqlUserRepository(session),
        boards=SqlBoardRepository(session),
        stages=SqlStageRepository(session),
        default_stages=SqlDefaultStageRepository(session),
        cards=SqlCardRepository(session),
        links=SqlCardLinkRepository(session),
        notes=SqlCardNoteRepository(session),
        mentors=SqlBoardMentorRepository(session),
        comments=SqlCommentRepository(session),
        reminders=SqlReminderRepository(session),
        card_moves=SqlCardMoveRepository(session),
        support_tickets=SqlSupportTicketRepository(session),
        ticket_messages=SqlTicketMessageRepository(session),
    )
