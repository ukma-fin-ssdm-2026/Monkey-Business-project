"""Тести вибірки карток для нагадувань про дедлайн (FR-016).

Інструмент: Claude Code
Застосування: перевірка SqlReminderRepository на SQLite в пам'яті.
Верифікація: запуск pytest; умови вибірки звірено з FR-016 і FR-018.
"""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from src.api.domain import Board, Card, ReminderLog, Stage, User
from src.api.repositories.sql import Base, build_repositories

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
WINDOW = timedelta(hours=24)


@pytest.fixture
def repos():
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield build_repositories(session)


def _seed(repos, **card_fields):
    user = repos.users.add(
        User(email="candidate@example.com", password_hash="x", role="candidate")
    )
    board = repos.boards.add(Board(owner_id=user.id))
    stage = repos.stages.add(Stage(board_id=board.id, name="Скринінг", order_index=0))
    fields = dict(
        board_id=board.id,
        stage_id=stage.id,
        company="Acme",
        position="Dev",
        position_index=0,
        deadline=NOW + timedelta(hours=10),
    )
    fields.update(card_fields)
    return repos.cards.add(Card(**fields))


def test_card_with_deadline_inside_window_is_due(repos):
    card = _seed(repos)

    due = repos.reminders.list_due(NOW, WINDOW)

    assert [(d.card.id, d.recipient_email) for d in due] == [
        (card.id, "candidate@example.com")
    ]


@pytest.mark.parametrize(
    "fields",
    [
        {"deadline": None},
        {"deadline": NOW + timedelta(hours=30)},
        {"deadline": NOW - timedelta(hours=1)},
        {"notifications_enabled": False},
        {"status": "rejected"},
    ],
    ids=["no-deadline", "too-far", "past", "notifications-off", "closed"],
)
def test_card_outside_conditions_is_not_due(repos, fields):
    _seed(repos, **fields)

    assert repos.reminders.list_due(NOW, WINDOW) == []


def test_logged_reminder_is_not_sent_again(repos):
    card = _seed(repos)
    repos.reminders.record(ReminderLog(card_id=card.id, deadline=card.deadline))

    assert repos.reminders.list_due(NOW, WINDOW) == []


def test_changed_deadline_triggers_a_new_reminder(repos):
    card = _seed(repos)
    repos.reminders.record(ReminderLog(card_id=card.id, deadline=card.deadline))
    card.deadline = NOW + timedelta(hours=20)
    repos.cards.save(card)

    assert [d.card.id for d in repos.reminders.list_due(NOW, WINDOW)] == [card.id]


def test_failed_attempt_is_retried_then_marked_sent(repos):
    card = _seed(repos)
    repos.reminders.record(
        ReminderLog(card_id=card.id, deadline=card.deadline, status="failed")
    )
    assert [d.card.id for d in repos.reminders.list_due(NOW, WINDOW)] == [card.id]

    repos.reminders.record(ReminderLog(card_id=card.id, deadline=card.deadline))

    assert repos.reminders.list_due(NOW, WINDOW) == []
