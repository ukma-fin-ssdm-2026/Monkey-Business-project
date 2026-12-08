"""Add reminder_log table.

Revision ID: 0006
Revises: 0005

Інструмент: Claude Code
Застосування: Журнал надісланих нагадувань про дедлайн (FR-016, REL-3).
Унікальність (card_id, deadline, channel) не дає надіслати лист двічі на
той самий дедлайн; status фіксує невдалі спроби (REL-3).
Верифікація: перевірено upgrade/downgrade і тести репозиторію.
"""

from alembic import op
import sqlalchemy as sa


revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reminder_log",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("card_id", sa.Uuid(), nullable=False),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "channel",
            sa.Enum(
                "in_app",
                "email",
                name="reminder_channel",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "sent",
                "failed",
                name="reminder_status",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["card_id"],
            ["cards.id"],
            name=op.f("fk_reminder_log_card_id_cards"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reminder_log")),
        sa.UniqueConstraint(
            "card_id",
            "deadline",
            "channel",
            name=op.f("uq_reminder_log_card_id"),
        ),
    )
    op.create_index(
        op.f("ix_reminder_log_card_id"), "reminder_log", ["card_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_reminder_log_card_id"), table_name="reminder_log")
    op.drop_table("reminder_log")
