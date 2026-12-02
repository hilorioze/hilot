from dataclasses import dataclass
from enum import StrEnum
from typing import NewType

from .text import RichText

AccountId = NewType("AccountId", int)
ChatId = NewType("ChatId", int)
MessageId = NewType("MessageId", int)


# a private chat is with a person, a chat with a bot is apart
class ChatKind(StrEnum):
    PRIVATE = "private"
    BOT = "bot"
    GROUP = "group"
    CHANNEL = "channel"


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceMessage:
    account_id: AccountId
    chat_id: ChatId
    message_id: MessageId

    # as written, without formatting
    text: str

    chat_kind: ChatKind
    is_saved_messages: bool

    # the owner's own message, which the account can edit; the other side of a private chat calls the commands too
    is_outgoing: bool

    # a link preview isn't media of the message
    has_media: bool
    # a video note, a sticker or a poll has no caption, so nothing can be written into it
    takes_text: bool

    @property
    def is_private(self) -> bool:
        return self.chat_kind == ChatKind.PRIVATE

    # reactions in saved messages are tags available only with premium
    def allows_reactions(self) -> bool:
        return not self.is_saved_messages

    def shows_progress(self) -> bool:
        return self.is_private and self.allows_reactions()

    def reports_failures(self) -> bool:
        return self.is_private


# a message holds its media and links, or telegram copies a part of them into a reply when the replied message is in a chat the account can't open
@dataclass(frozen=True, slots=True, kw_only=True)
class ContentLocation:
    chat_id: ChatId
    message_id: MessageId

    is_external_reply: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Link:
    url: str

    # the link as written in the message text and its utf-16 offset, to quote it in replies
    text: str
    offset: int


# what a command can take from a message, and the message it replies to
@dataclass(frozen=True, slots=True, kw_only=True)
class MessageContent:
    location: ContentLocation

    links: list[Link]
    # a file, so not a link preview, a poll or a location
    has_media: bool

    # the replied message, or its copy in the reply when the account can't open its chat; a copy replies to nothing
    reply: ContentLocation | None


class AnswerKind(StrEnum):
    RESULT = "result"
    ERROR = "error"


@dataclass(frozen=True, slots=True, kw_only=True)
class AnswerEntry:
    kind: AnswerKind
    text: RichText


# what a command did; a command over several links can both succeed and fail
@dataclass(frozen=True, slots=True, kw_only=True)
class CommandAnswer:
    entries: list[AnswerEntry]
