from typing import cast

from pyrogram.enums import ChatType, MessageMediaType
from pyrogram.types import Chat, Message

from hilot.domain.value_objects.message import (
    AccountId,
    ChatId,
    ChatKind,
    MessageId,
    SourceMessage,
)

_CHAT_KINDS: dict[ChatType, ChatKind] = {
    ChatType.PRIVATE: ChatKind.PRIVATE,
    ChatType.BOT: ChatKind.BOT,
    ChatType.GROUP: ChatKind.GROUP,
    ChatType.SUPERGROUP: ChatKind.GROUP,
    ChatType.FORUM: ChatKind.GROUP,
    # the direct messages of a channel are a group of their own
    ChatType.DIRECT: ChatKind.GROUP,
    ChatType.CHANNEL: ChatKind.CHANNEL,
}

# the messages with a text or a caption
_TEXT_MEDIA: set[MessageMediaType | None] = {
    None,
    MessageMediaType.WEB_PAGE,
    MessageMediaType.PHOTO,
    MessageMediaType.VIDEO,
    MessageMediaType.AUDIO,
    MessageMediaType.DOCUMENT,
    MessageMediaType.ANIMATION,
    MessageMediaType.VOICE,
}


def parse_source(*, message: Message, account_id: AccountId) -> SourceMessage:
    # kurigram types every field as optional, telegram sends each message with its chat
    chat: Chat = cast(Chat, message.chat)

    is_saved_messages: bool = chat.id == account_id

    return SourceMessage(
        account_id=account_id,
        chat_id=ChatId(cast(int, chat.id)),
        message_id=MessageId(message.id),
        # the text of a media message is its caption
        text=str(message.text or message.caption or ""),
        chat_kind=_CHAT_KINDS[cast(ChatType, chat.type)],
        is_saved_messages=is_saved_messages,
        # telegram marks the messages of saved messages incoming, and a forwarded one can't be edited
        is_outgoing=bool(message.outgoing)
        or (is_saved_messages and message.forward_origin is None),
        has_media=message.media not in {None, MessageMediaType.WEB_PAGE},
        takes_text=message.media in _TEXT_MEDIA,
    )
