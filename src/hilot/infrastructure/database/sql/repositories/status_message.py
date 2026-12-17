from datetime import datetime
from typing import override

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from hilot.domain.entities.status_message import StatusMessage
from hilot.domain.interfaces.repositories.status_message import StatusMessageRepository
from hilot.domain.value_objects.message import SourceMessage
from hilot.infrastructure.database.sql.converters import (
    convert_status_message_entity_to_row,
    convert_status_message_model_to_entity,
)
from hilot.infrastructure.database.sql.models.status_message import StatusMessageModel


class SQLStatusMessageRepository(StatusMessageRepository):
    def __init__(self, *, session: AsyncSession) -> None:
        self._session: AsyncSession = session

    @override
    async def get(self, source: SourceMessage) -> StatusMessage | None:
        model: StatusMessageModel | None = await self._session.get(
            StatusMessageModel, (source.account_id, source.chat_id, source.message_id)
        )

        if model is None:
            return None

        return convert_status_message_model_to_entity(model)

    @override
    async def add(self, status_message: StatusMessage) -> None:
        # concurrent retries can both see the same telegram delivery
        await self._session.execute(
            insert(StatusMessageModel)
            .values(convert_status_message_entity_to_row(status_message))
            .on_conflict_do_nothing()
        )

    @override
    async def delete(self, status_message: StatusMessage) -> None:
        await self._session.execute(
            delete(StatusMessageModel).where(
                StatusMessageModel.account_id == status_message.account_id,
                StatusMessageModel.chat_id == status_message.chat_id,
                StatusMessageModel.message_id == status_message.message_id,
            ),
        )

    @override
    async def delete_expired(self, now: datetime) -> None:
        await self._session.execute(
            delete(StatusMessageModel).where(StatusMessageModel.expires_at <= now)
        )
