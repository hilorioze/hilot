from datetime import UTC, datetime

from hilot.domain.entities.status_message import StatusMessage
from hilot.domain.interfaces.adapters.messenger import StatusAnnouncer
from hilot.domain.interfaces.repositories.status_message import StatusMessageRepository
from hilot.domain.interfaces.unit_of_work import UnitOfWork
from hilot.domain.value_objects.download import DownloadRequest
from hilot.domain.value_objects.message import MessageId, SourceMessage


# a request that waits says what for until its answer comes or the owner calls it off
class RequestStatus:
    def __init__(
        self,
        *,
        status_announcer: StatusAnnouncer,
        status_message_repository: StatusMessageRepository,
        uow: UnitOfWork,
    ) -> None:
        self._status_announcer: StatusAnnouncer = status_announcer
        self._status_message_repository: StatusMessageRepository = status_message_repository
        self._uow: UnitOfWork = uow

    async def show_space_wait(self, request: DownloadRequest) -> None:
        source: SourceMessage = request.source

        # the request waits again after each retry, and shows it once
        if await self._find(source) is not None:
            return

        status_message_id: MessageId = await self._status_announcer.announce_space_wait(
            source=source, is_command=request.answers_command()
        )

        async with self._uow:
            await self._status_message_repository.add(
                StatusMessage(
                    account_id=source.account_id,
                    chat_id=source.chat_id,
                    message_id=source.message_id,
                    status_message_id=status_message_id,
                    shown_at=datetime.now(UTC),
                )
            )

    async def clear(self, source: SourceMessage) -> None:
        if (status_message := await self._find(source)) is None:
            return

        await self._status_announcer.clear_status(status_message)

        await self._forget(status_message)

    async def withdraw(self, source: SourceMessage) -> None:
        if (status_message := await self._find(source)) is None:
            return

        await self._status_announcer.withdraw_status(source=source, status_message=status_message)

        await self._forget(status_message)

    async def _find(self, source: SourceMessage) -> StatusMessage | None:
        async with self._uow:
            return await self._status_message_repository.get(source)

    async def _forget(self, status_message: StatusMessage) -> None:
        async with self._uow:
            await self._status_message_repository.delete(status_message)
