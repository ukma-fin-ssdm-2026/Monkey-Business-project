"""Тести звернень у підтримку (FR-025, US-001).

Інструмент: Claude Code
Застосування: перевірка API звернень через HTTP із справжніми SQL-репозиторіями
на SQLite в пам'яті: доступ за ролями, валідація, статуси й листування.
Верифікація: запуск pytest; сценарії звірено з критеріями прийняття US-001.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.api import auth, db
from src.api.domain import User
from src.api.main import app
from src.api.repositories.sql import Base, build_repositories


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch):
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine)

    def make(email, role):
        user = User(email=email, password_hash="unused", role=role)  # pragma: allowlist secret
        with sessions.begin() as session:
            build_repositories(session).users.add(user)
        token = auth._issue_token(user).access_token
        return {"Authorization": f"Bearer {token}"}

    def override_repositories():
        with sessions.begin() as session:
            yield build_repositories(session)

    monkeypatch.setenv(
        "JWT_SECRET", "test-support-secret-at-least-32-bytes-long"  # pragma: allowlist secret
    )
    monkeypatch.setitem(app.dependency_overrides, db.get_repositories, override_repositories)
    users = {
        "candidate": make("candidate@example.com", "candidate"),
        "mentor": make("mentor@example.com", "mentor"),
        "admin": make("admin@example.com", "admin"),
    }
    return TestClient(app), users


def _create(client, headers, subject="Не приходить лист", message="Деталі проблеми"):
    return client.post(
        "/v1/support/tickets",
        json={"subject": subject, "message": message},
        headers=headers,
    )


def test_candidate_creates_open_ticket_with_first_message(api):
    client, users = api

    response = _create(client, users["candidate"])

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "open"
    assert body["author_email"] == "candidate@example.com"
    assert [m["content"] for m in body["messages"]] == ["Деталі проблеми"]


def test_mentor_can_create_ticket_but_admin_cannot(api):
    client, users = api

    assert _create(client, users["mentor"]).status_code == 201
    assert _create(client, users["admin"]).status_code == 403


@pytest.mark.parametrize("subject,message", [("   ", "текст"), ("тема", ""), ("", "")])
def test_blank_subject_or_message_is_rejected(api, subject, message):
    client, users = api

    response = _create(client, users["candidate"], subject, message)

    assert response.status_code == 422
    admin_list = client.get("/v1/support/tickets", headers=users["admin"]).json()
    assert admin_list == []


def test_user_sees_only_own_tickets_and_admin_sees_all(api):
    client, users = api
    _create(client, users["candidate"], subject="Від кандидата")
    _create(client, users["mentor"], subject="Від ментора")

    own = client.get("/v1/support/tickets", headers=users["candidate"]).json()
    all_ = client.get("/v1/support/tickets", headers=users["admin"]).json()

    assert [t["subject"] for t in own] == ["Від кандидата"]
    assert {t["subject"] for t in all_} == {"Від кандидата", "Від ментора"}


def test_other_user_gets_404_for_foreign_ticket(api):
    client, users = api
    ticket_id = _create(client, users["candidate"]).json()["id"]

    response = client.get(f"/v1/support/tickets/{ticket_id}", headers=users["mentor"])

    assert response.status_code == 404


def test_admin_reply_moves_ticket_to_in_progress_and_author_sees_it(api):
    client, users = api
    ticket_id = _create(client, users["candidate"]).json()["id"]

    reply = client.post(
        f"/v1/support/tickets/{ticket_id}/messages",
        json={"content": "Перевіряємо"},
        headers=users["admin"],
    )

    assert reply.status_code == 201
    assert reply.json()["status"] == "in_progress"
    seen = client.get(f"/v1/support/tickets/{ticket_id}", headers=users["candidate"]).json()
    assert seen["status"] == "in_progress"
    assert [(m["sender_email"], m["content"]) for m in seen["messages"]][-1] == (
        "admin@example.com",
        "Перевіряємо",
    )


def test_author_follow_up_keeps_status(api):
    client, users = api
    ticket_id = _create(client, users["candidate"]).json()["id"]

    response = client.post(
        f"/v1/support/tickets/{ticket_id}/messages",
        json={"content": "Ще деталі"},
        headers=users["candidate"],
    )

    assert response.status_code == 201
    assert response.json()["status"] == "open"


def test_closing_removes_ticket_from_open_filter_and_blocks_replies(api):
    client, users = api
    ticket_id = _create(client, users["candidate"]).json()["id"]

    closed = client.patch(
        f"/v1/support/tickets/{ticket_id}", json={"status": "closed"}, headers=users["admin"]
    )

    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"
    open_list = client.get("/v1/support/tickets?status=open", headers=users["admin"]).json()
    closed_list = client.get("/v1/support/tickets?status=closed", headers=users["admin"]).json()
    assert open_list == []
    assert [t["id"] for t in closed_list] == [ticket_id]
    reply = client.post(
        f"/v1/support/tickets/{ticket_id}/messages",
        json={"content": "Ще питання"},
        headers=users["candidate"],
    )
    assert reply.status_code == 409


def test_only_admin_changes_status(api):
    client, users = api
    ticket_id = _create(client, users["candidate"]).json()["id"]

    response = client.patch(
        f"/v1/support/tickets/{ticket_id}",
        json={"status": "closed"},
        headers=users["candidate"],
    )

    assert response.status_code == 403


def test_unknown_status_filter_and_missing_token(api):
    client, users = api

    assert client.get("/v1/support/tickets?status=done", headers=users["admin"]).status_code == 422
    assert client.get("/v1/support/tickets").status_code == 401
