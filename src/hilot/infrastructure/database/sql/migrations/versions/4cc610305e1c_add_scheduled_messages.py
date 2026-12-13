"""add the scheduled messages of the accounts"""

import sqlalchemy as sa
from alembic import op

revision: str = "4cc610305e1c"
down_revision: str | None = "5c3f8a2e1d47"


def upgrade() -> None:
    op.create_table(
        "scheduled_messages",
        sa.Column("account_id", sa.BigInteger(), nullable=False),
        sa.Column("fingerprint", sa.BigInteger(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("account_id", "fingerprint", name=op.f("pk_scheduled_messages")),
    )
    op.create_index(op.f("ix_scheduled_messages_expires_at"), "scheduled_messages", ["expires_at"])


def downgrade() -> None:
    op.drop_index(op.f("ix_scheduled_messages_expires_at"), table_name="scheduled_messages")
    op.drop_table("scheduled_messages")
