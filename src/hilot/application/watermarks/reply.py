from dataclasses import dataclass

from hilot.application.media.status import RequestStatus
from hilot.domain.interfaces.adapters.messenger import (
    CommandAnswerer,
    MessageReader,
    ProgressIndicator,
)
from hilot.domain.interfaces.adapters.watermark_detector import DetectableMediaMatcher
from hilot.domain.interfaces.adapters.watermark_formatter import WatermarkFormatter
from hilot.domain.value_objects.message import AnswerEntry, AnswerKind, CommandAnswer
from hilot.domain.value_objects.text import RichText
from hilot.domain.value_objects.watermark import WatermarkReply


@dataclass(frozen=True, slots=True, kw_only=True)
class ReplyWatermarkCheckDTO:
    reply: WatermarkReply


class ReplyWatermarkCheck:
    def __init__(
        self,
        *,
        command_answerer: CommandAnswerer,
        message_reader: MessageReader,
        progress_indicator: ProgressIndicator,
        watermark_formatter: WatermarkFormatter,
        media_matcher: DetectableMediaMatcher,
        request_status: RequestStatus,
    ) -> None:
        self._command_answerer: CommandAnswerer = command_answerer
        self._message_reader: MessageReader = message_reader
        self._progress_indicator: ProgressIndicator = progress_indicator
        self._watermark_formatter: WatermarkFormatter = watermark_formatter
        self._media_matcher: DetectableMediaMatcher = media_matcher
        self._request_status: RequestStatus = request_status

    async def __call__(self, data: ReplyWatermarkCheckDTO) -> None:
        if await self._message_reader.is_called_off(
            source=data.reply.source, shows_progress=data.reply.shows_progress
        ):
            await self._request_status.withdraw(data.reply.source)

            return

        await self._command_answerer.answer_command(
            source=data.reply.source,
            answer=CommandAnswer(
                entries=[
                    AnswerEntry(
                        kind=AnswerKind.RESULT if result.is_verdict() else AnswerKind.ERROR,
                        text=RichText.plain(
                            self._watermark_formatter.format_result(
                                result=result, size_limit=self._media_matcher.get_size_limit()
                            )
                        ),
                    )
                    for result in data.reply.results
                ]
            ),
        )

        # the media of a link can wait for disk space before the check
        await self._request_status.clear(data.reply.source)

        # an edit keeps the reactions, so the reaction is taken off after it
        if data.reply.shows_progress:
            await self._progress_indicator.hide_progress(data.reply.source)
