"""Add configurable default stages.

Revision ID: 0005
Revises: 0004

Інструмент: GitHub Copilot
Застосування: Таблиця глобальних стандартних етапів з початковим набором (FR-024).
Верифікація: Після налаштування етапів і реєстрації кандидата вручну
перевірив, що нова дошка містить збережений набір.
"""

from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "default_stages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("order_index", sa.Integer(), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_default_stages_name"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_default_stages")),
        sa.UniqueConstraint("name", name=op.f("uq_default_stages_name")),
    )
    op.create_index(
        op.f("ix_default_stages_order_index"),
        "default_stages",
        ["order_index"],
        unique=False,
    )

    table = sa.table(
        "default_stages",
        sa.column("id", sa.Uuid()),
        sa.column("name", sa.String()),
        sa.column("order_index", sa.Integer()),
    )
    op.bulk_insert(
        table,
        [
            {"id": uuid4(), "name": "Відгук", "order_index": 0},
            {"id": uuid4(), "name": "Скринінг", "order_index": 1},
            {"id": uuid4(), "name": "Технічне інтерв'ю", "order_index": 2},
            {"id": uuid4(), "name": "Офер", "order_index": 3},
        ],
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_default_stages_order_index"),
        table_name="default_stages",
    )
    op.drop_table("default_stages")
