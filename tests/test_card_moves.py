"""Тести історії переміщень карток (US-006).

Інструмент: Claude Code
Застосування: перевірка запису card_moves при створенні картки та її
переміщенні між етапами; перестановка в межах етапу історії не пише.
Верифікація: запуск pytest (SQLite в пам'яті, справжні SQL-репозиторії).
"""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from src.api.domain import Board, Stage, User
from src.api.repositories.sql import Base, build_repositories
from src.api.routers.cards import create_card, move_card
from src.api.schemas import CardCreate, CardMove


@pytest.fixture
def setup():
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        repos = build_repositories(session)
        owner = repos.users.add(
            User(email="owner@example.com", password_hash="x", role="candidate")
        )
        board = repos.boards.add(Board(owner_id=owner.id))
        stages = [
            repos.stages.add(Stage(board_id=board.id, name=name, order_index=i))
            for i, name in enumerate(("Відгук", "Скринінг", "Офер"))
        ]
        yield repos, owner, board, stages


def _create(repos, owner, board, stage):
    return create_card(
        CardCreate(company="Acme", position="Dev", stage_id=stage.id),
        board_id=board.id,
        user=owner,
        repos=repos,
    )


def _move(repos, owner, board, card_id, stage, position=0):
    return move_card(
        CardMove(stage_id=stage.id, position_index=position),
        board_id=board.id,
        card_id=card_id,
        user=owner,
        repos=repos,
    )


def test_creating_a_card_records_its_first_stage(setup):
    repos, owner, board, stages = setup

    card = _create(repos, owner, board, stages[0])

    [entry] = repos.card_moves.list_for_board(board.id)
    assert (entry.card_id, entry.from_stage_id, entry.to_stage_id, entry.moved_by) == (
        card.id,
        None,
        stages[0].id,
        owner.id,
    )


def test_moves_between_stages_are_recorded_in_order(setup):
    repos, owner, board, stages = setup
    card = _create(repos, owner, board, stages[0])

    _move(repos, owner, board, card.id, stages[1])
    _move(repos, owner, board, card.id, stages[2])

    path = [
        (e.from_stage_id, e.to_stage_id)
        for e in repos.card_moves.list_for_board(board.id)
    ]
    assert path == [
        (None, stages[0].id),
        (stages[0].id, stages[1].id),
        (stages[1].id, stages[2].id),
    ]


def test_reorder_within_a_stage_is_not_a_move(setup):
    repos, owner, board, stages = setup
    first = _create(repos, owner, board, stages[0])
    _create(repos, owner, board, stages[0])

    _move(repos, owner, board, first.id, stages[0], position=1)

    assert all(
        e.from_stage_id is None for e in repos.card_moves.list_for_board(board.id)
    )


def test_history_is_kept_per_board(setup):
    repos, owner, board, stages = setup
    _create(repos, owner, board, stages[0])
    other_owner = repos.users.add(
        User(email="other@example.com", password_hash="x", role="candidate")
    )
    other_board = repos.boards.add(Board(owner_id=other_owner.id))

    assert repos.card_moves.list_for_board(other_board.id) == []
