from datetime import UTC, datetime, timedelta
from typing import cast, override

from pyrogram import Client, filters
from pyrogram.enums import ChatType, UserStatus
from pyrogram.filters import Filter
from pyrogram.raw.base.update import Update as RawUpdate
from pyrogram.types import Chat, Message, Update, User


# the messages caught up on after a downtime longer than `max_age` are left alone
class RecentFilter(Filter):
    def __init__(self, max_age: timedelta) -> None:
        self._max_age: timedelta = max_age

    @override
    async def __call__(self, _: Client, update: Update | RawUpdate) -> bool:
        # a message handler filters only messages
        date: datetime = cast(datetime, cast(Message, update).date)

        # kurigram returns naive dates in the local time zone
        return datetime.now(UTC) - date.astimezone(UTC) <= self._max_age


class BotChatFilter(Filter):
    @override
    async def __call__(self, _: Client, update: Update | RawUpdate) -> bool:
        # telegram sends each message with its chat
        return cast(Chat, cast(Message, update).chat).type == ChatType.BOT


# the account itself comes online when one of the owner's clients does
class OwnOnlineFilter(Filter):
    @override
    async def __call__(self, client: Client, update: Update | RawUpdate) -> bool:
        # a user status handler filters only users, and the client knows its account once started
        user: User = cast(User, update)

        return user.id == cast(User, client.me).id and user.status == UserStatus.ONLINE


COMMAND: Filter = filters.regex(r"^\.\w")

DOWNLOAD_COMMAND: Filter = filters.command(["dl", "download"], prefixes=".")
TRANSCRIPTION_COMMAND: Filter = filters.command(["stt"], prefixes=".")
WATERMARK_COMMAND: Filter = filters.command(["synth", "synthid"], prefixes=".")
KNOWN_COMMAND: Filter = DOWNLOAD_COMMAND | TRANSCRIPTION_COMMAND | WATERMARK_COMMAND

# the chats of `bot.commands_only_chats`, filled in before the client starts
COMMANDS_ONLY_CHAT: filters.chat = filters.chat()

# the bots would take what the automatic features say for messages to them
AUTOMATIC: Filter = ~BotChatFilter() & ~COMMANDS_ONLY_CHAT

# the owner calls the commands anywhere, the other side of a private chat in it
CALLER: Filter = filters.me | (filters.private & ~BotChatFilter())

OWN_ONLINE: Filter = OwnOnlineFilter()
