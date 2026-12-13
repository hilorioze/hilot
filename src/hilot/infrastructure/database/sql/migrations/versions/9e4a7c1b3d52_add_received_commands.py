"""add the commands of the other side waiting to be read"""

import sqlalchemy as sa
from alembic import op

revision: str = "9e4a7c1b3d52"
down_revision: str | None = "2b6e0d9c4f81"


def upgrade() -> None:
    op.create_table(
        "received_commands",
        sa.Column("account_id", sa.BigInteger(), nullable=False),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("message_id", sa.BigInteger(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint(
            "account_id", "chat_id", "message_id", name=op.f("pk_received_commands")
        ),
    )
    op.create_index(op.f("ix_received_commands_expires_at"), "received_commands", ["expires_at"])


def downgrade() -> None:
    op.drop_index(op.f("ix_received_commands_expires_at"), table_name="received_commands")
    op.drop_table("received_commands")
