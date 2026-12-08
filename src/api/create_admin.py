"""
Інструмент: Copilot
Застосування: Безпечне початкове створення адміністратора поза публічною
реєстрацією; пароль вводиться інтерактивно й зберігається лише як хеш.
Верифікація: Запустив CLI, створив адміна, переконався, що пароль не
відображається, увійшов із ним і перевірив відмову для повторного email.
"""

from __future__ import annotations

import sys
from getpass import getpass

from pydantic import EmailStr, TypeAdapter, ValidationError

from .auth import _hash_password
from .db import _session_factory
from .domain import User
from .repositories.base import Repositories
from .repositories.sql import build_repositories
from .schemas import UserRole

_email_adapter = TypeAdapter(EmailStr)


def create_admin_account(repos: Repositories, email: str, password: str) -> User:
    try:
        normalized_email = str(_email_adapter.validate_python(email)).lower()
    except ValidationError as exc:
        raise ValueError("Вкажіть коректну email-адресу") from exc

    if not 8 <= len(password) <= 128:
        raise ValueError("Пароль має містити від 8 до 128 символів")
    if repos.users.get_by_email(normalized_email) is not None:
        raise ValueError("Обліковий запис із таким email уже існує")

    return repos.users.add(
        User(
            email=normalized_email,
            password_hash=_hash_password(password),
            role=UserRole.admin.value,
        )
    )


def main() -> None:
    email = input("Email адміністратора: ").strip()
    password = getpass("Пароль (8–128 символів): ")
    confirmation = getpass("Повторіть пароль: ")
    if password != confirmation:
        print("Паролі не збігаються.", file=sys.stderr)
        raise SystemExit(1)

    try:
        with _session_factory().begin() as session:
            admin = create_admin_account(build_repositories(session), email, password)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from exc

    print(f"Адміністратора {admin.email} створено.")


if __name__ == "__main__":
    main()
