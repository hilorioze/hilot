from dataclasses import dataclass
from datetime import UTC, datetime

from hilot.domain.entities.received_command import ReceivedCommand
from hilot.domain.interfaces.adapters.messenger import ChatReader, OwnerActivityReader
from hilot.domain.interfaces.repositories.received_command import ReceivedCommandRepository
from hilot.domain.interfaces.unit_of_work import UnitOfWork
from hilot.domain.value_objects.message import AccountId, ChatId, MessageId, SourceMessage


# the commands of the other side are no news to the owner, but the messages before them are
class CommandReader:
    def __init__(
        self,
        *,
        chat_reader: ChatReader,
        received_command_repository: ReceivedCommandRepository,
        uow: UnitOfWork,
    ) -> None:
        self._chat_reader: ChatReader = chat_reader
        self._received_command_repository: ReceivedCommandRepository = received_command_repository
        self._uow: UnitOfWork = uow

    async def read_commands(self, *, account_id: AccountId, chat_id: ChatId) -> None:
        unread_message_ids: list[MessageId] = await self._chat_reader.get_unread_message_ids(
            chat_id
        )

        async with self._uow:
            command_ids: set[MessageId] = set(
                await self._received_command_repository.get_message_ids(
                    account_id=account_id, chat_id=chat_id
                )
            )

        # reading a message reads the ones before it too, so the commands are read up to the first other unread message
        read_count: int = 0
        for message_id in unread_message_ids:
            if message_id not in command_ids:
                break

            read_count += 1

        if read_count:
            await self._chat_reader.read_chat(
                chat_id=chat_id, max_message_id=unread_message_ids[read_count - 1]
            )

        # the commands read now or by the owner are done, the ones after an unread message wait for the next time
        async with self._uow:
            await self._received_command_repository.delete(
                account_id=account_id,
                chat_id=chat_id,
                message_ids=list(command_ids - set(unread_message_ids[read_count:])),
            )


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadCommandDTO:
    source: SourceMessage


class ReadCommand:
    def __init__(
        self,
        *,
        command_reader: CommandReader,
        owner_activity_reader: OwnerActivityReader,
        received_command_repository: ReceivedCommandRepository,
        uow: UnitOfWork,
    ) -> None:
        self._command_reader: CommandReader = command_reader
        self._owner_activity_reader: OwnerActivityReader = owner_activity_reader
        self._received_command_repository: ReceivedCommandRepository = received_command_repository
        self._uow: UnitOfWork = uow

    async def __call__(self, data: ReadCommandDTO) -> None:
        async with self._uow:
            await self._received_command_repository.add(
                ReceivedCommand(
                    account_id=data.source.account_id,
                    chat_id=data.source.chat_id,
                    message_id=data.source.message_id,
                    received_at=datetime.now(UTC),
                )
            )

        # reading shows the account online, so while the owner is away the commands are read once they come online
        if await self._owner_activity_reader.is_owner_active():
            await self._command_reader.read_commands(
                account_id=data.source.account_id, chat_id=data.source.chat_id
            )


# the owner coming online reads the commands that came while the account was offline
class ReadReceivedCommands:
    def __init__(
        self,
        *,
        account_id: AccountId,
        command_reader: CommandReader,
        received_command_repository: ReceivedCommandRepository,
        uow: UnitOfWork,
    ) -> None:
        self._account_id: AccountId = account_id
        self._command_reader: CommandReader = command_reader
        self._received_command_repository: ReceivedCommandRepository = received_command_repository
        self._uow: UnitOfWork = uow

    async def __call__(self) -> None:
        async with self._uow:
            chat_ids: list[ChatId] = await self._received_command_repository.get_chat_ids(
                self._account_id
            )

        for chat_id in chat_ids:
            await self._command_reader.read_commands(account_id=self._account_id, chat_id=chat_id)
