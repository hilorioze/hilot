"""add the accounts whose bots are running"""

import sqlalchemy as sa
from alembic import op

revision: str = "2b6e0d9c4f81"
down_revision: str | None = "7c3147722f00"


def upgrade() -> None:
    op.create_table(
        "running_accounts",
        sa.Column("account_id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("account_id", name=op.f("pk_running_accounts")),
    )
    op.create_index(op.f("ix_running_accounts_expires_at"), "running_accounts", ["expires_at"])


def downgrade() -> None:
    op.drop_index(op.f("ix_running_accounts_expires_at"), table_name="running_accounts")
    op.drop_table("running_accounts")
