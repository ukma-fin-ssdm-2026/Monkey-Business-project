# Інструмент: Codex
# Застосування: Тести авторизації /metrics, відмови БД та підрахунків FR-026
# для двох облікових записів із різними дошками.
# Верифікація: Три тести пройшли локально через pytest.

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.api import db
from src.api.main import app
from src.api.repositories.sql import Base, DefaultStageRow

SCRAPE_TOKEN = "local-metrics-test-token"  # pragma: allowlist secret
SCRAPE_HEADERS = {"Authorization": f"Bearer {SCRAPE_TOKEN}"}


@pytest.fixture
def client(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with sessionmaker(engine)() as seed:
        seed.add_all([
            DefaultStageRow(id=uuid4(), name=name, order_index=index)
            for index, name in enumerate(["Відгук", "Скринінг", "Технічне інтерв'ю", "Офер"])
        ])
        seed.commit()
    factory = sessionmaker(engine)
    monkeypatch.setattr(db, "_session_factory", lambda: factory)
    monkeypatch.setenv("METRICS_SCRAPE_TOKEN", SCRAPE_TOKEN)
    monkeypatch.setenv(
        "JWT_SECRET", "test-jwt-signing-key-long-enough-32"
    )  # pragma: allowlist secret
    yield TestClient(app)
    engine.dispose()


def samples(client):
    response = client.get("/metrics", headers=SCRAPE_HEADERS)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain;")
    return {
        (sample.name, frozenset(sample.labels.items())): sample.value
        for family in text_string_to_metric_families(response.text)
        for sample in family.samples
    }


def test_metrics_requires_dedicated_credentials(client, monkeypatch):
    assert "/metrics" not in client.get("/openapi.json").json()["paths"]
    assert client.get("/metrics").status_code == 401
    assert (
        client.get("/metrics", headers={"Authorization": "Bearer wrong"}).status_code
        == 401
    )
    monkeypatch.delenv("METRICS_SCRAPE_TOKEN")
    assert client.get("/metrics", headers=SCRAPE_HEADERS).status_code == 404


def test_database_error_fails_scrape(client, monkeypatch):
    def unavailable():
        raise SQLAlchemyError("test database error")

    monkeypatch.setattr(db, "usage_totals", unavailable)
    response = client.get("/metrics", headers=SCRAPE_HEADERS)
    assert response.status_code == 503
    assert "interview_board_usage" not in response.text
    assert "test database error" not in response.text


def test_totals_and_route_templates_across_two_accounts(client):
    before = samples(client)
    board_ids = []
    for index in range(2):
        registered = client.post(
            "/v1/auth/register",
            json={
                "email": f"candidate{index}@example.com",
                "password": "test-candidate-password",  # pragma: allowlist secret
            },
        )
        assert registered.status_code == 201
        headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
        board = client.get("/v1/boards", headers=headers).json()[0]["id"]
        board_ids.append(board)
        stage = client.get(f"/v1/boards/{board}/stages", headers=headers).json()[0][
            "id"
        ]
        cards = f"/v1/boards/{board}/cards"
        response = client.post(
            cards,
            headers=headers,
            json={"company": "Acme", "position": "Developer", "stage_id": stage},
        )
        assert response.status_code == 201
        assert client.get(cards, headers=headers).status_code == 200

    unknown_path = f"/v1/missing/{uuid4()}"
    assert client.get(unknown_path).status_code == 404

    after = samples(client)
    for entity in ("users", "boards", "cards"):
        key = ("interview_board_usage", frozenset({"entity": entity}.items()))
        assert before[key] == 0
        assert after[key] == 2

    labels = frozenset(
        {
            "route": "/v1/boards/{board_id}/cards",
            "method": "GET",
            "status": "200",
        }.items()
    )
    for metric in (
        "interview_board_http_requests_total",
        "interview_board_http_request_duration_seconds_count",
    ):
        key = (metric, labels)
        assert after[key] - before.get(key, 0) == 2

    response = client.get("/metrics", headers=SCRAPE_HEADERS)
    assert all(board_id not in response.text for board_id in board_ids)
    assert unknown_path not in response.text
