"""Add card_moves history table.

Revision ID: 0007
Revises: 0006

Інструмент: Claude Code
Застосування: Історія переходів карток між етапами (US-006) як основа
аналітики конверсії (FR-019–FR-021). Для наявних карток міграція додає
початковий запис «створено на поточному етапі» з часом створення картки,
бо попередні переходи ніде не зберігалися.
Верифікація: tests/test_card_moves.py; upgrade/downgrade на PostgreSQL.
"""

from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    card_moves = op.create_table(
        "card_moves",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("card_id", sa.Uuid(), nullable=False),
        sa.Column("board_id", sa.Uuid(), nullable=False),
        sa.Column("from_stage_id", sa.Uuid(), nullable=True),
        sa.Column("to_stage_id", sa.Uuid(), nullable=True),
        sa.Column("moved_by", sa.Uuid(), nullable=True),
        sa.Column("moved_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["card_id"],
            ["cards.id"],
            name=op.f("fk_card_moves_card_id_cards"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["board_id"],
            ["boards.id"],
            name=op.f("fk_card_moves_board_id_boards"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["from_stage_id"],
            ["stages.id"],
            name=op.f("fk_card_moves_from_stage_id_stages"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["to_stage_id"],
            ["stages.id"],
            name=op.f("fk_card_moves_to_stage_id_stages"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["moved_by"],
            ["users.id"],
            name=op.f("fk_card_moves_moved_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_card_moves")),
    )
    op.create_index(
        op.f("ix_card_moves_card_id"), "card_moves", ["card_id"], unique=False
    )
    op.create_index(
        "ix_card_moves_board_moved_at",
        "card_moves",
        ["board_id", "moved_at"],
        unique=False,
    )

    # Typed columns, so ids come back as UUID on every driver.
    cards_table = sa.table(
        "cards",
        sa.column("id", sa.Uuid()),
        sa.column("board_id", sa.Uuid()),
        sa.column("stage_id", sa.Uuid()),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    cards = op.get_bind().execute(sa.select(cards_table)).all()
    if cards:
        op.bulk_insert(
            card_moves,
            [
                {
                    "id": uuid4(),
                    "card_id": card.id,
                    "board_id": card.board_id,
                    "from_stage_id": None,
                    "to_stage_id": card.stage_id,
                    "moved_by": None,
                    "moved_at": card.created_at,
                }
                for card in cards
            ],
        )


def downgrade() -> None:
    op.drop_index("ix_card_moves_board_moved_at", table_name="card_moves")
    op.drop_index(op.f("ix_card_moves_card_id"), table_name="card_moves")
    op.drop_table("card_moves")
