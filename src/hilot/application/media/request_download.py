from dataclasses import dataclass

from hilot.application.accounts.running import RunningAccountCheck
from hilot.application.commands.reply_chain import ReplyChain
from hilot.domain.interfaces.adapters.download_scheduler import DownloadScheduler
from hilot.domain.interfaces.adapters.failure_formatter import FailureFormatter
from hilot.domain.interfaces.adapters.messenger import (
    CommandAnswerer,
    ProgressIndicator,
    UploadLimitReader,
)
from hilot.domain.value_objects.download import (
    DownloadPurpose,
    DownloadRequest,
    DownloadTrigger,
)
from hilot.domain.value_objects.message import (
    AnswerEntry,
    AnswerKind,
    CommandAnswer,
    Link,
    MessageContent,
    SourceMessage,
)
from hilot.domain.value_objects.text import RichText

from .links import SupportedLinkFinder


@dataclass(frozen=True, slots=True, kw_only=True)
class RequestDownloadDTO:
    source: SourceMessage
    trigger: DownloadTrigger
    content: MessageContent


class RequestDownload:
    def __init__(
        self,
        *,
        reply_chain: ReplyChain,
        link_finder: SupportedLinkFinder,
        progress_indicator: ProgressIndicator,
        command_answerer: CommandAnswerer,
        failure_formatter: FailureFormatter,
        upload_limit_reader: UploadLimitReader,
        download_scheduler: DownloadScheduler,
        running_account_check: RunningAccountCheck,
    ) -> None:
        self._reply_chain: ReplyChain = reply_chain
        self._link_finder: SupportedLinkFinder = link_finder
        self._progress_indicator: ProgressIndicator = progress_indicator
        self._command_answerer: CommandAnswerer = command_answerer
        self._failure_formatter: FailureFormatter = failure_formatter
        self._upload_limit_reader: UploadLimitReader = upload_limit_reader
        self._download_scheduler: DownloadScheduler = download_scheduler
        self._running_account_check: RunningAccountCheck = running_account_check

    async def __call__(self, data: RequestDownloadDTO) -> None:
        if await self._running_account_check.is_handled_by_sender(data.source):
            return

        content: MessageContent = (
            # links no extractor takes count too, the answer tells there's nothing to download
            await self._reply_chain.find(
                content=data.content, takes=lambda content: bool(content.links)
            )
            # a message with links downloads them by itself, never the links of the messages it replies to
            if data.trigger == DownloadTrigger.COMMAND
            else data.content
        )
        links: list[Link] = await self._link_finder.find_supported_links(content.links)

        request: DownloadRequest = DownloadRequest(
            source=data.source,
            trigger=data.trigger,
            purpose=DownloadPurpose.DELIVERY,
            links=links,
            # the media stays in the chat of the source, where a message replied to from another chat isn't
            reply_to=content.location.message_id
            if content.location.chat_id == data.source.chat_id
            else data.source.message_id,
            size_limit=self._upload_limit_reader.get_upload_limit(),
        )

        # a message without supported links is left alone, a command says so
        if not links:
            if request.is_commanded():
                await self._command_answerer.answer_command(
                    source=request.source,
                    answer=CommandAnswer(
                        entries=[
                            AnswerEntry(
                                kind=AnswerKind.ERROR,
                                text=RichText.plain(self._failure_formatter.format_no_links()),
                            )
                        ]
                    ),
                )

            return

        if request.shows_progress():
            await self._progress_indicator.show_progress(data.source)

        await self._download_scheduler.schedule_download(request)
