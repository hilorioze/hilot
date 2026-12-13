from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import ClassVar

from hilot.domain.value_objects.message import AccountId, ChatId, MessageId


# a command of the other side of a private chat, read once nothing the owner hasn't read comes before it
@dataclass(frozen=True, slots=True, kw_only=True)
class ReceivedCommand:
    # an owner who doesn't come online for a week reads the chat by then
    _LIFETIME: ClassVar[timedelta] = timedelta(weeks=1)

    account_id: AccountId
    chat_id: ChatId
    message_id: MessageId

    received_at: datetime = field(compare=False)

    def get_expiry(self) -> datetime:
        return self.received_at + self._LIFETIME
