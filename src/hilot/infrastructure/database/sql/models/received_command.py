from datetime import datetime

from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class ReceivedCommandModel(Base):
    __tablename__ = "received_commands"

    account_id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(primary_key=True)

    received_at: Mapped[datetime]
    expires_at: Mapped[datetime] = mapped_column(index=True)
