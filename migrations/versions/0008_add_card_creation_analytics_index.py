"""Index cards by board and creation time for analytics cohorts.

Revision ID: 0008
Revises: 0007

Використання ШІ: GitHub Copilot — додано індекс за дошкою і датою створення
картки для фільтрації аналітичної когорти (FR-021).
Верифікація: У PostgreSQL перевірив наявність індексу
`ix_cards_board_created_at` і його колонок `board_id`, `created_at`.
"""

from alembic import op


revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_cards_board_created_at",
        "cards",
        ["board_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_cards_board_created_at", table_name="cards")
