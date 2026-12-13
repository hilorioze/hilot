from datetime import datetime

from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class RunningAccountModel(Base):
    __tablename__ = "running_accounts"

    # telegram's user id, not a generated one
    account_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)

    expires_at: Mapped[datetime] = mapped_column(index=True)
