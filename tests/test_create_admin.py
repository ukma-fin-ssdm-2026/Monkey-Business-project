"""
Інструмент: Copilot
Застосування: Тести безпечного створення початкового адміністратора з CLI.
Верифікація: Створив адміна через CLI, перевірив приховане введення пароля,
увійшов із новим акаунтом і підтвердив відмову для повторного email.
"""

import pytest

from src.api.auth import _verify_password
from src.api.create_admin import create_admin_account
from src.api.domain import User
from src.api.repositories.base import Repositories
from src.api.schemas import UserRole

TEST_PASSWORD = "correct-horse"  # pragma: allowlist secret


class InMemoryUserRepository:
    def __init__(self) -> None:
        self.items: dict[str, User] = {}

    def add(self, user: User) -> User:
        self.items[user.email] = user
        return user

    def get_by_email(self, email: str) -> User | None:
        return self.items.get(email)


def _repositories() -> Repositories:
    return Repositories(
        users=InMemoryUserRepository(),
        boards=None,
        stages=None,
        cards=None,
        links=None,
        notes=None,
    )


def test_create_admin_account_normalizes_email_and_hashes_password():
    repos = _repositories()

    admin = create_admin_account(repos, "Admin@Example.com", TEST_PASSWORD)

    assert admin.email == "admin@example.com"
    assert admin.role == UserRole.admin.value
    assert admin.is_active is True
    assert admin.password_hash != TEST_PASSWORD
    assert _verify_password(TEST_PASSWORD, admin.password_hash)


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("not-an-email", TEST_PASSWORD),
        ("admin@example.com", "short"),
        ("admin@example.com", "x" * 129),
    ],
)
def test_create_admin_account_rejects_invalid_input(email: str, password: str):
    with pytest.raises(ValueError):
        create_admin_account(_repositories(), email, password)


def test_create_admin_account_rejects_existing_email():
    repos = _repositories()
    create_admin_account(repos, "admin@example.com", TEST_PASSWORD)

    with pytest.raises(ValueError, match="існує"):
        create_admin_account(repos, "ADMIN@example.com", "other-valid-password")
