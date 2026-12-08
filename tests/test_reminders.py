"""Тести надсилання нагадувань про дедлайн (FR-016).

Інструмент: Claude Code
Застосування: перевірка send_due_reminders з підставленим відправником.
Верифікація: запуск pytest.
"""

from datetime import datetime, timedelta, timezone

from src.api.domain import Card, DueReminder
from src.api.mailer import MailError
from src.api.reminders import build_message, send_due_reminders
from src.api.repositories.base import Repositories

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)


class FakeReminders:
    def __init__(self, due):
        self.due = due
        self.logged = []

    def list_due(self, now, window):
        return list(self.due)

    def record(self, entry):
        self.logged.append(entry)
        return entry


def _due(email="a@example.com"):
    card = Card(
        board_id=None,
        stage_id=None,
        company="Acme",
        position="Dev",
        position_index=0,
        deadline=NOW + timedelta(hours=5),
    )
    return DueReminder(card=card, recipient_email=email)


def _repos(reminders):
    return Repositories(
        users=None, boards=None, stages=None, cards=None, links=None, notes=None,
        reminders=reminders,
    )


def test_message_mentions_company_position_and_deadline():
    subject, text = build_message(_due())

    assert "Acme" in subject and "Dev" in subject
    assert "08.12.2026 о 17:00" in text


def test_sends_one_email_per_due_card_and_logs_it():
    due = _due()
    reminders = FakeReminders([due])
    calls = []

    count = send_due_reminders(
        _repos(reminders), NOW, send=lambda *args: calls.append(args)
    )

    assert count == 1
    assert calls[0][0] == "a@example.com"
    assert [(e.card_id, e.deadline) for e in reminders.logged] == [
        (due.card.id, due.card.deadline)
    ]


def test_failed_send_is_logged_as_failed_and_other_cards_still_sent():
    reminders = FakeReminders([_due(), _due("b@example.com")])

    def flaky(to, *_):
        if to == "a@example.com":
            raise MailError("down")

    count = send_due_reminders(_repos(reminders), NOW, send=flaky)

    assert count == 1
    assert [(e.status) for e in reminders.logged] == ["failed", "sent"]


def test_nothing_due_sends_nothing():
    assert send_due_reminders(_repos(FakeReminders([])), NOW, send=lambda *a: 1 / 0) == 0


def test_scheduler_is_off_unless_enabled(monkeypatch):
    from src.api import reminders

    monkeypatch.delenv("REMINDERS_ENABLED", raising=False)
    assert reminders.reminders_enabled() is False
    monkeypatch.setenv("REMINDERS_ENABLED", "true")
    assert reminders.reminders_enabled() is True


def test_scheduler_registers_the_job_and_shuts_down(monkeypatch):
    from src.api import reminders

    monkeypatch.setenv("REMINDER_INTERVAL_MINUTES", "5")
    scheduler = reminders.start_scheduler()
    try:
        job = scheduler.get_job("deadline-reminders")
        assert job.func is reminders.run_reminder_job
        assert job.trigger.interval == timedelta(minutes=5)
    finally:
        scheduler.shutdown(wait=False)
