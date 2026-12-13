from datetime import datetime

from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class ScheduledMessageModel(Base):
    __tablename__ = "scheduled_messages"

    account_id: Mapped[int] = mapped_column(primary_key=True)
    fingerprint: Mapped[int] = mapped_column(primary_key=True)

    expires_at: Mapped[datetime] = mapped_column(index=True)
