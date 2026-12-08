"""Надсилання листів через Mailtrap.

Інструмент: Claude Code
Застосування: спільна функція відправки для нагадувань про дедлайн (FR-016).
Налаштування читаються з тих самих змінних середовища, що й для листів-запрошень
(MAILTRAP_API_TOKEN, MAIL_FROM_EMAIL, MAILTRAP_SANDBOX, MAILTRAP_INBOX_ID).
Верифікація: тести з підставленим клієнтом Mailtrap (tests/test_mailer.py).
"""

from __future__ import annotations

import logging
import os

import mailtrap as mt
import requests

logger = logging.getLogger(__name__)


class MailError(Exception):
    """Лист не надіслано: неповні налаштування або збій провайдера."""


def send_email(to: str, subject: str, text: str, category: str) -> None:
    token = os.getenv("MAILTRAP_API_TOKEN")
    sender = os.getenv("MAIL_FROM_EMAIL", "").strip()
    mode = os.getenv("MAILTRAP_SANDBOX", "false").lower()
    inbox_id = os.getenv("MAILTRAP_INBOX_ID", "").strip()
    if (
        not token
        or not sender
        or mode not in {"true", "false"}
        or (mode == "true" and not inbox_id)
    ):
        raise MailError("email configuration is incomplete or invalid")

    mail = mt.Mail(
        sender=mt.Address(
            email=sender, name=os.getenv("MAIL_FROM_NAME", "Interview Board")
        ),
        to=[mt.Address(email=to)],
        subject=subject,
        text=text,
        category=category,
    )
    try:
        client = mt.MailtrapClient(
            token=token,
            sandbox=mode == "true",
            inbox_id=inbox_id if mode == "true" else None,
        )
        client.send(mail)
    except (mt.MailtrapError, requests.RequestException) as e:
        raise MailError(f"provider failed: {e}") from e
