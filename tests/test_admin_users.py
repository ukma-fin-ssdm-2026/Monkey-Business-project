"""
Інструмент: Copilot
Застосування: Регресійні тести FR-023 для API-авторизації, пагінації,
блокування/розблокування й SQL-репозиторію.
Верифікація: Через Swagger UI перевірив адмінський список і пагінацію,
відмову в доступі не-адміністратору та вхід заблокованого користувача.
"""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.api import auth, db
from src.api.domain import User
from src.api.main import app
from src.api.repositories.base import Repositories
from src.api.repositories.sql import Base, SqlUserRepository


class InMemoryUserRepository:
    def __init__(self, users: list[User]) -> None:
        self.items = {user.id: user for user in users}

    def get(self, user_id):
        return self.items.get(user_id)

    def get_by_email(self, email: str):
        return next((user for user in self.items.values() if user.email == email), None)

    def save(self, user: User) -> User:
        self.items[user.id] = user
        return user

    def list_users(self, *, limit: int, offset: int) -> tuple[list[User], int]:
        users = sorted(self.items.values(), key=lambda user: (user.email, user.id))
        return users[offset : offset + limit], len(users)


def _user(email: str, role: str = "candidate") -> User:
    return User(
        email=email,
        password_hash="unused-hash",  # pragma: allowlist secret
        role=role,
    )


@pytest.fixture
def admin_api(monkeypatch: pytest.MonkeyPatch):
    admin = _user("admin@example.com", role="admin")
    candidate = _user("candidate@example.com")
    mentor = _user("mentor@example.com", role="mentor")
    users = InMemoryUserRepository([admin, candidate, mentor])
    repos = Repositories(
        users=users,
        boards=None,
        stages=None,
        cards=None,
        links=None,
        notes=None,
    )

    def override_repositories():
        yield repos

    monkeypatch.setenv(
        "JWT_SECRET",
        "test-admin-users-secret-at-least-32-bytes",  # pragma: allowlist secret
    )
    monkeypatch.setitem(
        app.dependency_overrides, db.get_repositories, override_repositories
    )
    monkeypatch.setitem(
        app.dependency_overrides, db.get_login_attempts, lambda: object()
    )
    return (
        TestClient(app),
        users,
        admin,
        candidate,
        mentor,
    )


def _headers(user: User) -> dict[str, str]:
    token = auth._issue_token(user).access_token
    return {"Authorization": f"Bearer {token}"}


def test_admin_user_list_is_paginated_and_excludes_secrets(admin_api):
    client, _, admin, _, _ = admin_api

    response = client.get("/v1/admin/users?limit=1&offset=1", headers=_headers(admin))

    assert response.status_code == 200
    body = response.json()
    assert body["pagination"] == {"limit": 1, "offset": 1, "total": 3}
    assert [item["email"] for item in body["items"]] == ["candidate@example.com"]
    assert set(body["items"][0]) == {
        "id",
        "email",
        "role",
        "is_active",
        "created_at",
    }


def test_admin_user_list_defaults_to_ten_users(admin_api):
    client, _, admin, _, _ = admin_api

    response = client.get("/v1/admin/users", headers=_headers(admin))

    assert response.status_code == 200
    assert response.json()["pagination"]["limit"] == 10


def test_admin_user_openapi_has_success_examples_and_actionable_auth_errors():
    openapi = app.openapi()
    get_users = openapi["paths"]["/v1/admin/users"]["get"]
    update_user = openapi["paths"]["/v1/admin/users/{user_id}"]["patch"]

    get_responses = get_users["responses"]
    assert get_responses["200"]["content"]["application/json"]["examples"]["user_page"]
    assert get_responses["401"]["description"] == "Потрібна автентифікація"
    assert "Перегляд списку доступний лише адміністратору" in str(
        get_responses["403"]["content"]["application/json"]["examples"]
    )

    update_responses = update_user["responses"]
    assert update_responses["200"]["content"]["application/json"]["examples"][
        "blocked_user"
    ]
    assert "409" in update_responses
    assert "404" in update_responses
    assert "422" in update_responses


def test_non_admin_cannot_list_or_change_users(admin_api):
    client, _, _, candidate, mentor = admin_api

    assert client.get("/v1/admin/users", headers=_headers(candidate)).status_code == 403
    assert (
        client.patch(
            f"/v1/admin/users/{mentor.id}",
            json={"is_active": False},
            headers=_headers(candidate),
        ).status_code
        == 403
    )


def test_block_and_unblock_invalidates_and_restores_existing_session(admin_api):
    client, users, admin, candidate, _ = admin_api
    admin_headers = _headers(admin)
    candidate_headers = _headers(candidate)

    blocked = client.patch(
        f"/v1/admin/users/{candidate.id}",
        json={"is_active": False},
        headers=admin_headers,
    )
    assert blocked.status_code == 200
    assert blocked.json()["is_active"] is False
    assert client.get("/v1/admin/users", headers=candidate_headers).status_code == 401
    assert (
        client.post(
            "/v1/auth/login",
            json={
                "email": candidate.email,
                "password": "any-password",  # pragma: allowlist secret
            },
        ).status_code
        == 401
    )

    unblocked = client.patch(
        f"/v1/admin/users/{candidate.id}",
        json={"is_active": True},
        headers=admin_headers,
    )
    assert unblocked.status_code == 200
    assert unblocked.json()["is_active"] is True
    assert client.get("/v1/admin/users", headers=candidate_headers).status_code == 403
    assert users.get(candidate.id).is_active is True


def test_admin_cannot_block_self_and_unknown_user_is_not_found(admin_api):
    client, _, admin, _, _ = admin_api
    headers = _headers(admin)

    self_block = client.patch(
        f"/v1/admin/users/{admin.id}",
        json={"is_active": False},
        headers=headers,
    )
    missing = client.patch(
        f"/v1/admin/users/{uuid4()}",
        json={"is_active": False},
        headers=headers,
    )

    assert self_block.status_code == 409
    assert missing.status_code == 404


def test_sql_user_repository_returns_stable_pages_and_total():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as session:
            repository = SqlUserRepository(session)
            for email in (
                "c@example.com",
                "a@example.com",
                "b@example.com",
            ):
                repository.add(_user(email))

            page, total = repository.list_users(limit=2, offset=1)

        assert [user.email for user in page] == ["b@example.com", "c@example.com"]
        assert total == 3
    finally:
        engine.dispose()
