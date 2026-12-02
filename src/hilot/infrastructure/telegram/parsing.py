from typing import Any, cast
from urllib.parse import urlsplit

from linkify_it import LinkifyIt
from linkify_it.main import Match
from pyrogram.enums import MessageEntityType, MessageMediaType
from pyrogram.raw.types.message import Message as RawMessage
from pyrogram.raw.types.message_reply_header import MessageReplyHeader
from pyrogram.types import Chat, ExternalReplyInfo, LinkPreviewOptions, Message, MessageEntity
from pyrogram.types.messages_and_media.message import Str

from hilot.domain.value_objects.media import AttachedMedia, FileId, FileUniqueId
from hilot.domain.value_objects.message import (
    ChatId,
    ContentLocation,
    Link,
    MessageContent,
    MessageId,
)

_LINK_TYPES: set[MessageEntityType] = {MessageEntityType.URL, MessageEntityType.TEXT_LINK}

# the web links, and linkify-it gives a link written without a scheme an empty one
_LINK_SCHEMAS: set[str] = {"", "http:", "https:"}

_LINKIFY: LinkifyIt = LinkifyIt()

_UNKNOWN_MIME_TYPE: str = "application/octet-stream"


def parse_content(message: Message) -> MessageContent:
    return MessageContent(
        location=ContentLocation(
            chat_id=_get_chat_id(message),
            message_id=MessageId(message.id),
            is_external_reply=False,
        ),
        links=parse_links(message),
        has_media=parse_attached_media(message) is not None,
        reply=_find_reply(message),
    )


def parse_external_copy(message: Message) -> MessageContent:
    return MessageContent(
        location=ContentLocation(
            chat_id=_get_chat_id(message), message_id=MessageId(message.id), is_external_reply=True
        ),
        links=_parse_external_reply_links(message),
        has_media=parse_attached_media(message.external_reply) is not None,
        reply=None,
    )


def _find_reply(message: Message) -> ContentLocation | None:
    # kurigram reads the replied message along with the message, but not from a chat the account can't open
    reply: Message | None = message.reply_to_message

    # a deleted replied message comes empty
    if reply is not None and not reply.empty:
        return ContentLocation(
            chat_id=_get_chat_id(reply), message_id=MessageId(reply.id), is_external_reply=False
        )

    if message.external_reply is not None:
        return ContentLocation(
            chat_id=_get_chat_id(message), message_id=MessageId(message.id), is_external_reply=True
        )

    return None


# kurigram types every field as optional, telegram sends each message with its chat
def _get_chat_id(message: Message) -> ChatId:
    return ChatId(cast(int, cast(Chat, message.chat).id))


def parse_attached_media(holder: Message | ExternalReplyInfo | None) -> AttachedMedia | None:
    if holder is None or holder.media is None:
        return None

    # the media types are named like the attributes holding them, the same on a message and an external reply, and a poll or a location has no file
    media: Any = getattr(holder, holder.media.value)

    if getattr(media, "file_id", None) is None:
        return None

    return AttachedMedia(
        file_id=FileId(media.file_id),
        file_unique_id=FileUniqueId(media.file_unique_id),
        # telegram keeps every photo as a jpeg, so it has no type of its own
        mime_type="image/jpeg"
        if holder.media == MessageMediaType.PHOTO
        else media.mime_type or _UNKNOWN_MIME_TYPE,
        size=media.file_size,
    )


def parse_links(message: Message) -> list[Link]:
    # the text of a media message is its caption
    return _find_links(
        text=cast(Str | None, message.text or message.caption),
        entities=message.entities or message.caption_entities or [],
    )


# a reply to a message in a chat the account can't open carries only the part of its text the reply quotes and the link of its preview
def _parse_external_reply_links(message: Message) -> list[Link]:
    # an external reply always comes with the header of a reply to a message, not to a story
    header: MessageReplyHeader = cast(MessageReplyHeader, cast(RawMessage, message.raw).reply_to)
    external_reply: ExternalReplyInfo = cast(ExternalReplyInfo, message.external_reply)
    preview: LinkPreviewOptions | None = external_reply.link_preview_options
    links: dict[str, Link] = {
        # kurigram parses only a quote chosen by hand, while the server quotes the replied message by itself too
        link.url: link
        for link in _find_text_links(header.quote_text)
    }

    # the preview of a quoted link adds nothing
    if preview is not None and preview.url is not None:
        links.setdefault(preview.url, Link(url=preview.url, text=preview.url, offset=0))

    return list(links.values())


def _find_links(*, text: Str | None, entities: list[MessageEntity]) -> list[Link]:
    links: dict[str, Link] = {}

    if text is None:
        return []

    for entity in entities:
        if entity.type not in _LINK_TYPES:
            continue

        # `Str` slices by the utf-16 offsets of the entities
        link_text: str = text[entity.offset : entity.offset + entity.length]

        # only a text link carries its url apart from the text
        url: str = _add_scheme(entity.url or link_text)

        # a link mentioned twice is downloaded once, and replies quote its first mention
        links.setdefault(url, Link(url=url, text=link_text, offset=entity.offset))

    return list(links.values())


# a quote keeps only the formatting of its text, the entities of its links are gone
def _find_text_links(text: str | None) -> list[Link]:
    links: dict[str, Link] = {}

    if text is None:
        return []

    # linkify-it finds nothing as `None`
    matches: list[Match] = _LINKIFY.match(text) or []

    for match in matches:
        if match.schema not in _LINK_SCHEMAS:
            continue

        url: str = _add_scheme(match.text)

        links.setdefault(
            url, Link(url=url, text=match.text, offset=_count_utf16(text[: match.index]))
        )

    return list(links.values())


# telegram measures the offsets in utf-16 code units
def _count_utf16(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


# telegram finds links written without a scheme too
def _add_scheme(url: str) -> str:
    return url if urlsplit(url).netloc else f"https://{url}"
