from dataclasses import dataclass

from hilot.domain.errors.messenger import CalledOffError
from hilot.domain.interfaces.adapters.messenger import MessageReader, ProgressIndicator
from hilot.domain.interfaces.adapters.postponement_scheduler import RetryScheduler
from hilot.domain.value_objects.download import DownloadRequest, DownloadResult

from .status import RequestStatus


@dataclass(frozen=True, slots=True, kw_only=True)
class PostponeMediaDTO:
    request: DownloadRequest

    # the downloaded media of a transcode that waits; a download waits before it has any
    result: DownloadResult | None


class PostponeMedia:
    def __init__(
        self,
        *,
        message_reader: MessageReader,
        progress_indicator: ProgressIndicator,
        request_status: RequestStatus,
        retry_scheduler: RetryScheduler,
    ) -> None:
        self._message_reader: MessageReader = message_reader
        self._progress_indicator: ProgressIndicator = progress_indicator
        self._request_status: RequestStatus = request_status
        self._retry_scheduler: RetryScheduler = retry_scheduler

    async def __call__(self, data: PostponeMediaDTO) -> None:
        if await self._message_reader.is_called_off(
            source=data.request.source, shows_progress=data.request.shows_progress()
        ):
            await self._request_status.withdraw(data.request.source)

            return

        # a request that would report its failure says what it waits for too
        if data.request.reports_failures():
            try:
                await self._request_status.show_space_wait(data.request)
            # the owner can delete the status while it's scheduled, which calls the request off under its reaction
            except CalledOffError:
                if data.request.shows_progress():
                    await self._progress_indicator.hide_progress(data.request.source)

                return

        if data.result is None:
            await self._retry_scheduler.schedule_download_retry(data.request)
        else:
            await self._retry_scheduler.schedule_transcode_retry(data.result)
