from datetime import UTC, datetime

from hilot.domain.interfaces.adapters.file_storage import FileStorageExpiry
from hilot.domain.interfaces.repositories.cached_transcript import (
    CachedTranscriptExpiryRepository,
)
from hilot.domain.interfaces.repositories.cached_watermark_check import (
    CachedWatermarkCheckRepository,
)
from hilot.domain.interfaces.repositories.delivered_part import DeliveredPartRepository
from hilot.domain.interfaces.repositories.received_command import ReceivedCommandRepository
from hilot.domain.interfaces.repositories.running_account import RunningAccountRepository
from hilot.domain.interfaces.repositories.status_message import StatusMessageRepository
from hilot.domain.interfaces.repositories.stored_file import StoredFileRepository
from hilot.domain.interfaces.unit_of_work import UnitOfWork


class DeleteExpiredData:
    def __init__(
        self,
        *,
        cached_watermark_check_repository: CachedWatermarkCheckRepository,
        cached_transcript_expiry_repository: CachedTranscriptExpiryRepository,
        stored_file_repository: StoredFileRepository,
        delivered_part_repository: DeliveredPartRepository,
        status_message_repository: StatusMessageRepository,
        running_account_repository: RunningAccountRepository,
        received_command_repository: ReceivedCommandRepository,
        file_storage_expiry: FileStorageExpiry,
        uow: UnitOfWork,
    ) -> None:
        self._cached_watermark_check_repository: CachedWatermarkCheckRepository = (
            cached_watermark_check_repository
        )
        self._cached_transcript_expiry_repository: CachedTranscriptExpiryRepository = (
            cached_transcript_expiry_repository
        )
        self._stored_file_repository: StoredFileRepository = stored_file_repository
        self._delivered_part_repository: DeliveredPartRepository = delivered_part_repository
        self._status_message_repository: StatusMessageRepository = status_message_repository
        self._running_account_repository: RunningAccountRepository = running_account_repository
        self._received_command_repository: ReceivedCommandRepository = received_command_repository
        self._file_storage_expiry: FileStorageExpiry = file_storage_expiry
        self._uow: UnitOfWork = uow

    async def __call__(self) -> None:
        now: datetime = datetime.now(UTC)

        async with self._uow:
            await self._cached_watermark_check_repository.delete_expired(now)
            await self._cached_transcript_expiry_repository.delete_expired(now)
            await self._stored_file_repository.delete_expired(now)
            await self._delivered_part_repository.delete_expired(now)
            await self._status_message_repository.delete_expired(now)
            await self._running_account_repository.delete_expired(now)
            await self._received_command_repository.delete_expired(now)

        await self._file_storage_expiry.delete_expired(now)
