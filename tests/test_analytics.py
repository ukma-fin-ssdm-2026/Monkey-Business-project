"""API-level scenarios for analytics counts, cohorts, funnel, and access.

Використання ШІ: GitHub Copilot — додано перевірки статусів когорти, історії
card_moves, меж періоду, конверсії та власності дошки (FR-019–FR-021).
Верифікація: У Swagger UI створив картки з різними статусами й етапами та
звірив звіт із очікуваними кількостями й доступом власника.
"""

from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from src.api import db
from src.api.domain import utcnow
from src.api.main import app
from src.api.repositories.sql import (
    Base,
    CardRow,
    CardMoveRow,
    DefaultStageRow,
)


@pytest.fixture
def analytics_env(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'analytics.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    with factory.begin() as session:
        session.add_all(
            [
                DefaultStageRow(id=uuid4(), name=name, order_index=index)
                for index, name in enumerate(
                    ("Відгук", "Скринінг", "Технічне інтерв'ю", "Офер")
                )
            ]
        )
    monkeypatch.setattr(db, "_session_factory", lambda: factory)
    monkeypatch.setenv(
        "JWT_SECRET", "analytics-test-secret-at-least-32-bytes"  # pragma: allowlist secret
    )
    client = TestClient(app, raise_server_exceptions=False)
    registered = client.post(
        "/v1/auth/register",
        json={
            "email": "analytics@example.com",
            "password": "analytics-password",  # pragma: allowlist secret
        },
    )
    assert registered.status_code == 201
    headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
    board_id = client.get("/v1/boards", headers=headers).json()[0]["id"]
    stages = client.get(f"/v1/boards/{board_id}/stages", headers=headers).json()
    yield client, factory, headers, board_id, stages
    client.close()
    engine.dispose()


def create_card(env, stage_id):
    client, _, headers, board_id, _ = env
    response = client.post(
        f"/v1/boards/{board_id}/cards",
        headers=headers,
        json={"company": "Example", "position": "Engineer", "stage_id": stage_id},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_analytics_counts_cohort_status_and_funnel_conversion(analytics_env):
    client, factory, headers, board_id, stages = analytics_env
    active_card = create_card(analytics_env, stages[0]["id"])
    closed_card = create_card(analytics_env, stages[0]["id"])

    for stage in stages[1:3]:
        moved = client.post(
            f"/v1/boards/{board_id}/cards/{closed_card['id']}/move",
            headers=headers,
            json={"stage_id": stage["id"], "position_index": 0},
        )
        assert moved.status_code == 200, moved.text
        closed_card = moved.json()
    closed = client.patch(
        f"/v1/boards/{board_id}/cards/{closed_card['id']}",
        headers=headers,
        json={"status": "offer_accepted"},
    )
    assert closed.status_code == 200

    today = utcnow().date().isoformat()
    response = client.get(
        f"/v1/boards/{board_id}/analytics",
        headers=headers,
        params={"from_date": today, "to_date": today},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["active_count"] == 1
    assert body["closed_count"] == 1
    assert [stage["card_count"] for stage in body["stages"]] == [2, 1, 1, 0]
    assert [stage["conversion_rate"] for stage in body["stages"]] == [
        None,
        50.0,
        100.0,
        0.0,
    ]
    assert body["from_date"] == today
    assert body["to_date"] == today

    with factory() as session:
        events = session.scalars(
            select(CardMoveRow)
            .where(CardMoveRow.card_id == UUID(closed_card["id"]))
            .order_by(CardMoveRow.moved_at)
        ).all()
    assert [(event.from_stage_id, event.to_stage_id) for event in events] == [
        (None, UUID(stages[0]["id"])),
        (UUID(stages[0]["id"]), UUID(stages[1]["id"])),
        (UUID(stages[1]["id"]), UUID(stages[2]["id"])),
    ]
    assert active_card["status"] == "active"


def test_analytics_filters_by_card_creation_period_and_validates_dates(analytics_env):
    client, factory, headers, board_id, stages = analytics_env
    card = create_card(analytics_env, stages[0]["id"])
    with factory.begin() as session:
        session.get(CardRow, UUID(card["id"])).created_at = utcnow().replace(
            year=utcnow().year - 1
        )

    today = utcnow().date().isoformat()
    current_period = client.get(
        f"/v1/boards/{board_id}/analytics",
        headers=headers,
        params={"from_date": today, "to_date": today},
    )
    assert current_period.status_code == 200
    assert current_period.json()["active_count"] == 0

    reversed_period = client.get(
        f"/v1/boards/{board_id}/analytics",
        headers=headers,
        params={"from_date": "2026-12-02", "to_date": "2026-12-01"},
    )
    assert reversed_period.status_code == 422
    assert reversed_period.json()["error"]["details"] == [
        {
            "field": "query",
            "message": "Value error, from_date не може бути пізніше за to_date",
            "provided_value": None,
        }
    ]


def test_analytics_requires_candidate_ownership(analytics_env):
    client, _, headers, board_id, _ = analytics_env
    other_user = client.post(
        "/v1/auth/register",
        json={
            "email": "other-candidate@example.com",
            "password": "other-password",  # pragma: allowlist secret
        },
    )
    assert other_user.status_code == 201
    other_headers = {"Authorization": f"Bearer {other_user.json()['access_token']}"}
    other_board_id = client.get("/v1/boards", headers=other_headers).json()[0]["id"]

    response = client.get(
        f"/v1/boards/{board_id}/analytics",
        params={
            "from_date": utcnow().date().isoformat(),
            "to_date": utcnow().date().isoformat(),
        },
    )
    assert response.status_code == 401

    forbidden = client.get(
        f"/v1/boards/{other_board_id}/analytics",
        headers=headers,
        params={
            "from_date": utcnow().date().isoformat(),
            "to_date": utcnow().date().isoformat(),
        },
    )
    assert forbidden.status_code == 403
