from typing import ClassVar, override

from hilot.domain.entities.status_message import StatusMessage
from hilot.domain.interfaces.adapters.messenger import (
    MessageDeleter,
    StatusAnnouncer,
    StatusReplier,
    TextEditor,
)
from hilot.domain.value_objects.message import MessageId, SourceMessage
from hilot.domain.value_objects.text import RichText


class ChatStatusAnnouncer(StatusAnnouncer):
    _SPACE_WAIT: ClassVar[str] = "waiting for disk space"

    def __init__(
        self,
        *,
        text_editor: TextEditor,
        status_replier: StatusReplier,
        message_deleter: MessageDeleter,
    ) -> None:
        self._text_editor: TextEditor = text_editor
        self._status_replier: StatusReplier = status_replier
        self._message_deleter: MessageDeleter = message_deleter

    @override
    async def announce_space_wait(self, *, source: SourceMessage, is_command: bool) -> MessageId:
        # the owner's command takes the status under its text like its answer, the other messages get it in reply
        if is_command and source.is_outgoing and source.takes_text:
            await self._text_editor.edit_text(
                source=source, text=RichText.plain(f"{source.text}\n\n{self._SPACE_WAIT}")
            )

            return source.message_id

        return await self._status_replier.reply_status(
            source=source, text=RichText.plain(self._SPACE_WAIT)
        )

    @override
    async def clear_status(self, status_message: StatusMessage) -> None:
        # the answer has taken the place of the status in the command
        if not status_message.is_in_command():
            await self._delete_reply(status_message)

    @override
    async def withdraw_status(
        self, *, source: SourceMessage, status_message: StatusMessage
    ) -> None:
        if status_message.is_in_command():
            await self._text_editor.edit_text(source=source, text=RichText.plain(source.text))
        else:
            await self._delete_reply(status_message)

    async def _delete_reply(self, status_message: StatusMessage) -> None:
        await self._message_deleter.delete_message(
            chat_id=status_message.chat_id, message_id=status_message.status_message_id
        )
