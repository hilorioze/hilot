from datetime import datetime
from typing import override

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from hilot.domain.entities.running_account import RunningAccount
from hilot.domain.interfaces.repositories.running_account import RunningAccountRepository
from hilot.domain.value_objects.message import AccountId
from hilot.infrastructure.database.sql.converters import convert_running_account_entity_to_row
from hilot.infrastructure.database.sql.models.running_account import RunningAccountModel
from hilot.infrastructure.database.sql.upsert import upsert


class SQLRunningAccountRepository(RunningAccountRepository):
    def __init__(self, *, session: AsyncSession) -> None:
        self._session: AsyncSession = session

    @override
    async def is_running(self, *, account_id: AccountId, now: datetime) -> bool:
        expires_at: datetime | None = await self._session.scalar(
            select(RunningAccountModel.expires_at).where(
                RunningAccountModel.account_id == account_id
            )
        )

        return expires_at is not None and expires_at > now

    @override
    async def save(self, running_account: RunningAccount) -> None:
        await upsert(
            session=self._session,
            model=RunningAccountModel,
            rows=[convert_running_account_entity_to_row(running_account)],
        )

    @override
    async def delete_expired(self, now: datetime) -> None:
        await self._session.execute(
            delete(RunningAccountModel).where(RunningAccountModel.expires_at <= now)
        )
