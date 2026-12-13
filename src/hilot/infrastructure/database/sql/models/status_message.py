from datetime import datetime

from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class StatusMessageModel(Base):
    __tablename__ = "status_messages"

    account_id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(primary_key=True)

    status_message_id: Mapped[int]

    shown_at: Mapped[datetime]
    expires_at: Mapped[datetime] = mapped_column(index=True)
