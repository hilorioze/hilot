"""add the status messages of the requests"""

import sqlalchemy as sa
from alembic import op

revision: str = "7c3147722f00"
down_revision: str | None = "4cc610305e1c"


def upgrade() -> None:
    op.create_table(
        "status_messages",
        sa.Column("account_id", sa.BigInteger(), nullable=False),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("message_id", sa.BigInteger(), nullable=False),
        sa.Column("status_message_id", sa.BigInteger(), nullable=False),
        sa.Column("shown_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint(
            "account_id", "chat_id", "message_id", name=op.f("pk_status_messages")
        ),
    )
    op.create_index(op.f("ix_status_messages_expires_at"), "status_messages", ["expires_at"])


def downgrade() -> None:
    op.drop_index(op.f("ix_status_messages_expires_at"), table_name="status_messages")
    op.drop_table("status_messages")
