from datetime import datetime
from typing import Protocol

from hilot.domain.entities.received_command import ReceivedCommand
from hilot.domain.value_objects.message import AccountId, ChatId, MessageId


class ReceivedCommandRepository(Protocol):
    async def get_chat_ids(self, account_id: AccountId) -> list[ChatId]: ...

    async def get_message_ids(
        self, *, account_id: AccountId, chat_id: ChatId
    ) -> list[MessageId]: ...

    async def add(self, received_command: ReceivedCommand) -> None: ...

    async def delete(
        self, *, account_id: AccountId, chat_id: ChatId, message_ids: list[MessageId]
    ) -> None: ...

    async def delete_expired(self, now: datetime) -> None: ...
