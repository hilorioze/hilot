"""split the cookies by the browser they come from"""

import sqlalchemy as sa
from alembic import op

revision: str = "5c3f8a2e1d47"
down_revision: str | None = "88e1a4cda226"


def upgrade() -> None:
    # the cookies from before come from the one browser of a setup
    op.add_column(
        "cookies", sa.Column("store", sa.String(), nullable=False, server_default="default")
    )
    op.alter_column("cookies", "store", server_default=None)

    op.drop_constraint(op.f("pk_cookies"), "cookies", type_="primary")
    op.create_primary_key(op.f("pk_cookies"), "cookies", ["store", "domain", "path", "name"])


def downgrade() -> None:
    # the table keeps one cookie of a name, so only the default store stays
    op.execute("DELETE FROM cookies WHERE store != 'default'")

    op.drop_constraint(op.f("pk_cookies"), "cookies", type_="primary")
    op.create_primary_key(op.f("pk_cookies"), "cookies", ["domain", "path", "name"])

    op.drop_column("cookies", "store")
