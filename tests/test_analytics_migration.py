"""Migration coverage for seeding card_moves from existing cards.

Використання ШІ: GitHub Copilot — додано сценарій перевірки початкового запису
історії для картки, що існувала до міграції 0007.
Верифікація: Після застосування міграції до БД із тестовою карткою звірив її
card_id, board_id, початковий етап і час створення в таблиці card_moves.
"""

from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text


def test_card_moves_migration_seeds_existing_cards(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'migration.db'}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(config, "0006")

    user_id, board_id, stage_id, card_id = [uuid4().hex for _ in range(4)]
    engine = create_engine(database_url)
    timestamp = "2026-01-01 00:00:00.000000"
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users "
                "(id, email, password_hash, role, is_active, created_at) "
                "VALUES (:id, :email, :password_hash, :role, :active, :created_at)"
            ),
            {
                "id": user_id,
                "email": "migration@example.com",
                "password_hash": "hash",  # pragma: allowlist secret
                "role": "candidate",
                "active": True,
                "created_at": timestamp,
            },
        )
        connection.execute(
            text(
                "INSERT INTO boards (id, owner_id, created_at) VALUES (:id, :owner_id, :created_at)"
            ),
            {"id": board_id, "owner_id": user_id, "created_at": timestamp},
        )
        connection.execute(
            text(
                "INSERT INTO stages "
                "(id, board_id, name, order_index, created_at) "
                "VALUES (:id, :board_id, :name, :order_index, :created_at)"
            ),
            {
                "id": stage_id,
                "board_id": board_id,
                "name": "Applied",
                "order_index": 0,
                "created_at": timestamp,
            },
        )
        connection.execute(
            text(
                "INSERT INTO cards "
                "(id, board_id, stage_id, company, position, "
                "notifications_enabled, status, position_index, created_at, updated_at) "
                "VALUES (:id, :board_id, :stage_id, :company, :position, "
                ":notifications_enabled, :status, :position_index, :created_at, "
                ":updated_at)"
            ),
            {
                "id": card_id,
                "board_id": board_id,
                "stage_id": stage_id,
                "company": "Example",
                "position": "Engineer",
                "notifications_enabled": True,
                "status": "active",
                "position_index": 0,
                "created_at": timestamp,
                "updated_at": timestamp,
            },
        )

    command.upgrade(config, "head")
    with engine.connect() as connection:
        history = (
            connection.execute(
                text(
                    "SELECT card_id, board_id, from_stage_id, to_stage_id, moved_at "
                    "FROM card_moves"
                )
            )
            .mappings()
            .all()
        )
    engine.dispose()

    assert len(history) == 1
    entry = history[0]
    assert entry["card_id"] == card_id
    assert entry["board_id"] == board_id
    assert entry["from_stage_id"] is None
    assert entry["to_stage_id"] == stage_id
    assert entry["moved_at"].startswith("2026-01-01")
