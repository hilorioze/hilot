from datetime import datetime
from typing import override

from sqlalchemy import ScalarResult, delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from hilot.domain.entities.received_command import ReceivedCommand
from hilot.domain.interfaces.repositories.received_command import ReceivedCommandRepository
from hilot.domain.value_objects.message import AccountId, ChatId, MessageId
from hilot.infrastructure.database.sql.converters import convert_received_command_entity_to_row
from hilot.infrastructure.database.sql.models.received_command import ReceivedCommandModel


class SQLReceivedCommandRepository(ReceivedCommandRepository):
    def __init__(self, *, session: AsyncSession) -> None:
        self._session: AsyncSession = session

    @override
    async def get_chat_ids(self, account_id: AccountId) -> list[ChatId]:
        chat_ids: ScalarResult[int] = await self._session.scalars(
            select(ReceivedCommandModel.chat_id)
            .where(ReceivedCommandModel.account_id == account_id)
            .distinct()
        )

        return [ChatId(chat_id) for chat_id in chat_ids]

    @override
    async def get_message_ids(self, *, account_id: AccountId, chat_id: ChatId) -> list[MessageId]:
        message_ids: ScalarResult[int] = await self._session.scalars(
            select(ReceivedCommandModel.message_id).where(
                ReceivedCommandModel.account_id == account_id,
                ReceivedCommandModel.chat_id == chat_id,
            )
        )

        return [MessageId(message_id) for message_id in message_ids]

    @override
    async def add(self, received_command: ReceivedCommand) -> None:
        # a command caught up on again after a restart is already there
        await self._session.execute(
            insert(ReceivedCommandModel)
            .values(convert_received_command_entity_to_row(received_command))
            .on_conflict_do_nothing()
        )

    @override
    async def delete(
        self, *, account_id: AccountId, chat_id: ChatId, message_ids: list[MessageId]
    ) -> None:
        await self._session.execute(
            delete(ReceivedCommandModel).where(
                ReceivedCommandModel.account_id == account_id,
                ReceivedCommandModel.chat_id == chat_id,
                ReceivedCommandModel.message_id.in_(message_ids),
            )
        )

    @override
    async def delete_expired(self, now: datetime) -> None:
        await self._session.execute(
            delete(ReceivedCommandModel).where(ReceivedCommandModel.expires_at <= now)
        )
