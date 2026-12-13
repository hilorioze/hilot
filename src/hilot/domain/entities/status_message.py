from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import ClassVar

from hilot.domain.value_objects.message import AccountId, ChatId, MessageId


# the message showing what a request waits for, until its answer comes
@dataclass(frozen=True, slots=True, kw_only=True)
class StatusMessage:
    # a request waits for disk space for minutes or hours, so a week is spare
    _LIFETIME: ClassVar[timedelta] = timedelta(weeks=1)

    account_id: AccountId
    chat_id: ChatId
    message_id: MessageId

    # a reply apart, or the owner's command itself, which takes the status under its text
    status_message_id: MessageId = field(compare=False)

    shown_at: datetime = field(compare=False)

    def is_in_command(self) -> bool:
        return self.status_message_id == self.message_id

    def get_expiry(self) -> datetime:
        return self.shown_at + self._LIFETIME
