from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from hilot.domain.entities.running_account import RunningAccount
from hilot.domain.interfaces.repositories.running_account import RunningAccountRepository
from hilot.domain.interfaces.unit_of_work import UnitOfWork
from hilot.domain.value_objects.message import AccountId, SourceMessage


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkAccountRunningDTO:
    # how long the bot catches up on the messages it missed while down
    catch_up_period: timedelta


class MarkAccountRunning:
    def __init__(
        self,
        *,
        account_id: AccountId,
        running_account_repository: RunningAccountRepository,
        uow: UnitOfWork,
    ) -> None:
        self._account_id: AccountId = account_id
        self._running_account_repository: RunningAccountRepository = running_account_repository
        self._uow: UnitOfWork = uow

    async def __call__(self, data: MarkAccountRunningDTO) -> None:
        async with self._uow:
            await self._running_account_repository.save(
                RunningAccount(
                    account_id=self._account_id,
                    expires_at=datetime.now(UTC) + data.catch_up_period,
                )
            )


# two accounts running hilot in one private chat would answer each other's answers forever and both handle each command, so the messages of the other account are left to its own hilot
class RunningAccountCheck:
    def __init__(
        self, *, running_account_repository: RunningAccountRepository, uow: UnitOfWork
    ) -> None:
        self._running_account_repository: RunningAccountRepository = running_account_repository
        self._uow: UnitOfWork = uow

    async def is_handled_by_sender(self, source: SourceMessage) -> bool:
        if source.is_outgoing or not source.is_private:
            return False

        async with self._uow:
            # the other side of a private chat is the chat itself
            return await self._running_account_repository.is_running(
                account_id=AccountId(source.chat_id), now=datetime.now(UTC)
            )
