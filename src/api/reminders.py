"""Нагадування про дедлайн за 24 години (FR-016, FR-018, REL-3).

Інструмент: Claude Code
Застосування: вибір карток, лист власнику дошки, запис у reminder_log та
фоновий планувальник APScheduler усередині контейнера API.
Верифікація: модульні тести з підставленим відправником листів
(tests/test_reminders.py); запуск планувальника перевірено вручну.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta
from typing import Callable

from .domain import DueReminder, ReminderLog, utcnow
from .mailer import MailError, send_email
from .repositories.base import Repositories

logger = logging.getLogger(__name__)

REMINDER_WINDOW = timedelta(hours=24)
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")

Sender = Callable[[str, str, str, str], None]


def build_message(due: DueReminder) -> tuple[str, str]:
    card = due.card
    subject = f"Нагадування: дедлайн {card.company} — {card.position}"
    text = (
        "Привіт!\n\n"
        f"Дедлайн по вакансії «{card.position}» ({card.company}) "
        f"настає {card.deadline:%d.%m.%Y о %H:%M} UTC, тобто менш ніж через 24 години.\n"
        f"Відкрити дошку: {FRONTEND_URL}\n\n"
        "Нагадування можна вимкнути в картці вакансії.\n"
    )
    return subject, text


def send_due_reminders(
    repos: Repositories, now: datetime | None = None, send: Sender = send_email
) -> int:
    """Надсилає листи для всіх карток у вікні 24 години, повертає кількість.

    Кожна спроба фіксується в reminder_log зі статусом sent або failed
    (REL-3). Невдала спроба не блокує повторну: наступний запуск знову
    вибере картку, поки лист не піде.
    """

    now = now or utcnow()
    sent = 0
    for due in repos.reminders.list_due(now, REMINDER_WINDOW):
        subject, text = build_message(due)
        try:
            send(due.recipient_email, subject, text, "Deadline reminder")
        except MailError as e:
            logger.warning("Reminder for card %s not sent: %s", due.card.id, e)
            repos.reminders.record(
                ReminderLog(
                    card_id=due.card.id, deadline=due.card.deadline, status="failed"
                )
            )
            continue
        repos.reminders.record(
            ReminderLog(card_id=due.card.id, deadline=due.card.deadline)
        )
        sent += 1
    return sent


def run_reminder_job() -> None:
    """Одна ітерація планувальника: власна транзакція БД, збої не зупиняють задачу."""

    from . import db
    from .repositories.sql import build_repositories

    try:
        with db._session_factory().begin() as session:
            count = send_due_reminders(build_repositories(session))
    except Exception:  # noqa: BLE001 - наступний запуск повторить спробу
        logger.exception("Reminder job failed")
        return
    if count:
        logger.info("Deadline reminders sent: %d", count)


def reminders_enabled() -> bool:
    return os.getenv("REMINDERS_ENABLED", "false").lower() == "true"


def start_scheduler():
    """Запускає APScheduler у фоновому потоці процесу API (див. діаграму розгортання)."""

    from apscheduler.schedulers.background import BackgroundScheduler

    minutes = int(os.getenv("REMINDER_INTERVAL_MINUTES", "2"))
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        run_reminder_job,
        "interval",
        minutes=minutes,
        id="deadline-reminders",
        max_instances=1,
        coalesce=True,
        next_run_time=utcnow() + timedelta(seconds=30),
    )
    scheduler.start()
    logger.info("Reminder scheduler started, interval %d min", minutes)
    return scheduler
