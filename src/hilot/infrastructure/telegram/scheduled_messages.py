import asyncio
import hashlib
from datetime import UTC, datetime, timedelta
from typing import ClassVar, cast

from pyrogram import Client, StopPropagation
from pyrogram.handlers import RawUpdateHandler, StopHandler
from pyrogram.raw.base.chat import Chat
from pyrogram.raw.base.message_media import MessageMedia
from pyrogram.raw.base.update import Update
from pyrogram.raw.base.user import User
from pyrogram.raw.functions.messages.send_inline_bot_result import SendInlineBotResult
from pyrogram.raw.functions.messages.send_media import SendMedia
from pyrogram.raw.functions.messages.send_message import SendMessage
from pyrogram.raw.functions.messages.send_multi_media import SendMultiMedia
from pyrogram.raw.types.document import Document
from pyrogram.raw.types.message import Message as RawMessage
from pyrogram.raw.types.message_media_document import MessageMediaDocument
from pyrogram.raw.types.message_media_photo import MessageMediaPhoto
from pyrogram.raw.types.message_reply_header import MessageReplyHeader
from pyrogram.raw.types.photo import Photo
from pyrogram.raw.types.update_delete_scheduled_messages import UpdateDeleteScheduledMessages
from pyrogram.raw.types.update_message_id import UpdateMessageID
from pyrogram.raw.types.update_new_channel_message import UpdateNewChannelMessage
from pyrogram.raw.types.update_new_message import UpdateNewMessage
from pyrogram.raw.types.update_new_scheduled_message import UpdateNewScheduledMessage
from pyrogram.raw.types.update_short_sent_message import UpdateShortSentMessage
from pyrogram.raw.types.updates_t import Updates
from pyrogram.utils import get_peer_id
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hilot.domain.errors.messenger import CalledOffError
from hilot.domain.value_objects.message import AccountId, ChatId, MessageId
from hilot.infrastructure.database.sql.models.scheduled_message import ScheduledMessageModel
from hilot.infrastructure.database.sql.upsert import upsert

from .account_status import AccountPresence

type SendQuery = SendMessage | SendMedia | SendMultiMedia | SendInlineBotResult


# a scheduled message comes back to the account as a new message once telegram sends it
class ScheduledMessageTracker:
    def __init__(
        self,
        *,
        session_maker: async_sessionmaker[AsyncSession],
        account_id: AccountId,
        max_message_age: timedelta,
    ) -> None:
        self._session_maker: async_sessionmaker[AsyncSession] = session_maker
        self._account_id: AccountId = account_id
        self._max_message_age: timedelta = max_message_age

        self._deliveries: dict[int, asyncio.Future[MessageId]] = {}
        # a chat numbers its scheduled messages apart from its messages
        self._random_ids: dict[tuple[ChatId, int], int] = {}

    def register(self, client: Client) -> None:
        # stop the account's deliveries before the router's handlers in the default group 0
        client.add_handler(RawUpdateHandler(self._handle_update), group=-1)
        # kurigram drops the updates that arrive while it stops, so a handler waiting for a delivery would never let it stop; wait for them first
        client.add_handler(StopHandler(self._wait_for_deliveries))

    async def wait_for_delivery(self, updates: Updates) -> dict[int, MessageId]:
        messages: list[RawMessage] = [
            cast(RawMessage, update.message)
            for update in updates.updates
            if isinstance(update, UpdateNewScheduledMessage)
        ]
        random_ids: dict[int, int] = {
            update.id: update.random_id
            for update in updates.updates
            if isinstance(update, UpdateMessageID)
        }

        await self._remember(messages)

        loop: asyncio.AbstractEventLoop = asyncio.get_running_loop()
        deliveries: dict[int, asyncio.Future[MessageId]] = {}

        for message in messages:
            random_id: int = random_ids[message.id]
            delivery: asyncio.Future[MessageId] = loop.create_future()

            self._random_ids[(ChatId(get_peer_id(message.peer_id)), message.id)] = random_id
            self._deliveries[random_id] = delivery
            deliveries[random_id] = delivery

        return {random_id: await delivery for random_id, delivery in deliveries.items()}

    async def _wait_for_deliveries(self, client: Client) -> None:
        del client

        # a delivery can start while the others are awaited
        while self._deliveries:
            await asyncio.wait(list(self._deliveries.values()))

    async def _remember(self, messages: list[RawMessage]) -> None:
        now: datetime = datetime.now(UTC)

        async with self._session_maker() as session, session.begin():
            await session.execute(
                delete(ScheduledMessageModel).where(
                    ScheduledMessageModel.account_id == self._account_id,
                    ScheduledMessageModel.expires_at <= now,
                )
            )
            await upsert(
                session=session,
                model=ScheduledMessageModel,
                rows=[
                    {
                        "account_id": self._account_id,
                        "fingerprint": _get_fingerprint(message),
                        "expires_at": self._get_expiry(message),
                    }
                    for message in messages
                ],
            )

    # the bot catches up on a delivery it missed while down as long as the handlers take a message that old
    def _get_expiry(self, message: RawMessage) -> datetime:
        # a scheduled message is dated with the time it's sent at
        return datetime.fromtimestamp(message.date, UTC) + self._max_message_age

    async def _handle_update(
        self, client: Client, update: Update, users: dict[int, User], chats: dict[int, Chat]
    ) -> None:
        del client, users, chats

        if isinstance(update, UpdateNewMessage | UpdateNewChannelMessage):
            # a service message is never scheduled
            if (
                isinstance(update.message, RawMessage)
                and update.message.from_scheduled
                and await self._is_remembered(update.message)
            ):
                raise StopPropagation
        elif isinstance(update, UpdateDeleteScheduledMessages):
            self._finish_deliveries(update)
        # the updates kurigram catches up on tell a delivered message by its random id
        elif isinstance(update, UpdateMessageID):
            self._finish_delivery(random_id=update.random_id, message_id=MessageId(update.id))

    async def _is_remembered(self, message: RawMessage) -> bool:
        async with self._session_maker() as session:
            return (
                await session.get(
                    ScheduledMessageModel, (self._account_id, _get_fingerprint(message))
                )
                is not None
            )

    # telegram deletes a scheduled message once it sends it, and an inline result once more after that
    def _finish_deliveries(self, update: UpdateDeleteScheduledMessages) -> None:
        chat_id: ChatId = ChatId(get_peer_id(update.peer))

        for index, scheduled_id in enumerate(update.messages):
            # the other sessions of the account schedule messages too
            if (random_id := self._random_ids.pop((chat_id, scheduled_id), None)) is None:
                continue

            self._finish_delivery(
                random_id=random_id,
                # the owner can delete a scheduled message before telegram sends it
                message_id=None
                if update.sent_messages is None
                else MessageId(update.sent_messages[index]),
            )

    def _finish_delivery(self, *, random_id: int, message_id: MessageId | None) -> None:
        # the delivery can come both live and caught up on
        if (delivery := self._deliveries.pop(random_id, None)) is None:
            return

        if message_id is None:
            delivery.set_exception(CalledOffError)
        else:
            delivery.set_result(message_id)


# telegram shows the account online when it sends a message, but not when it sends one on schedule
class MessageSender:
    # telegram sends a message scheduled less than 10s ahead at once
    _DELAY: ClassVar[int] = 12

    def __init__(
        self, *, client: Client, tracker: ScheduledMessageTracker, presence: AccountPresence
    ) -> None:
        self._client: Client = client
        self._tracker: ScheduledMessageTracker = tracker
        self._presence: AccountPresence = presence

    # the sent messages by their random ids; a random id sent before gets the message it went out with
    async def send(self, query: SendQuery) -> dict[int, MessageId]:
        if await self._presence.is_owner_active():
            # telegram answers a sent text with its id alone, and the rest with the full updates
            result: Updates | UpdateShortSentMessage = cast(
                Updates | UpdateShortSentMessage, await self._client.invoke(query)
            )
            self._presence.mark_shown()

            return self._read_message_ids(query=query, result=result)

        query.schedule_date = int(self._client.server_time) + self._DELAY

        # telegram answers a scheduled message with the full updates
        updates: Updates = cast(Updates, await self._client.invoke(query))

        return await self._tracker.wait_for_delivery(updates)

    @staticmethod
    def _read_message_ids(
        *, query: SendQuery, result: Updates | UpdateShortSentMessage
    ) -> dict[int, MessageId]:
        if isinstance(result, UpdateShortSentMessage):
            return {cast(SendMessage, query).random_id: MessageId(result.id)}

        return {
            update.random_id: MessageId(update.id)
            for update in result.updates
            if isinstance(update, UpdateMessageID)
        }


# a delivered message gets an id and an album id of its own, the rest stays as it was scheduled
def _get_fingerprint(message: RawMessage) -> int:
    reply_to_message_id: int | None = (
        message.reply_to.reply_to_msg_id
        if isinstance(message.reply_to, MessageReplyHeader)
        else None
    )
    digest: bytes = hashlib.blake2b(
        f"{get_peer_id(message.peer_id)}:{reply_to_message_id}:{_get_file_id(message.media)}:{message.message}".encode(),
        digest_size=8,
    ).digest()

    return int.from_bytes(digest, signed=True)


# a link preview can come after the message, a file comes with it
def _get_file_id(media: MessageMedia | None) -> int | None:
    if isinstance(media, MessageMediaPhoto):
        return cast(Photo, media.photo).id

    if isinstance(media, MessageMediaDocument):
        return cast(Document, media.document).id

    return None
