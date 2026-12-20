import asyncio
import hashlib
import logging
from collections.abc import Awaitable
from datetime import UTC, datetime, timedelta
from typing import ClassVar, cast

from pyrogram import Client, StopPropagation
from pyrogram.handlers import RawUpdateHandler, StopHandler
from pyrogram.raw.base.chat import Chat
from pyrogram.raw.base.message_media import MessageMedia
from pyrogram.raw.base.update import Update
from pyrogram.raw.base.updates_t import Updates as RawUpdates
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
type DeliveryUpdate = UpdateDeleteScheduledMessages | UpdateMessageID

_logger: logging.Logger = logging.getLogger(__name__)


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

        self._deliveries: dict[asyncio.Queue[DeliveryUpdate], dict[int, datetime]] = {}
        self._drained: asyncio.Event = asyncio.Event()

    def register(self, client: Client) -> None:
        # stop the account's deliveries before the router's handlers in the default group 0
        client.add_handler(RawUpdateHandler(self._handle_update), group=-1)
        # kurigram drops the updates that arrive while it stops, so a handler waiting for a delivery would never let it stop; wait for them first
        client.add_handler(StopHandler(self._wait_for_deliveries))

    async def wait_for_delivery(self, request: Awaitable[RawUpdates]) -> dict[int, MessageId]:
        # retries share telegram's ids and the delivery can reach kurigram before `invoke` returns
        confirmations: asyncio.Queue[DeliveryUpdate] = asyncio.Queue()
        fingerprints: dict[int, datetime] = {}
        self._deliveries[confirmations] = fingerprints
        self._drained.clear()

        try:
            # telegram answers a scheduled message with the full updates
            updates: Updates = cast(Updates, await request)
            random_ids: dict[int, int] = {
                update.id: update.random_id
                for update in updates.updates
                if isinstance(update, UpdateMessageID)
            }

            # each chat numbers its scheduled messages separately
            scheduled: dict[tuple[ChatId, int], int] = {}
            for update in updates.updates:
                if isinstance(update, UpdateNewScheduledMessage):
                    message: RawMessage = cast(RawMessage, update.message)
                    chat_id: ChatId = ChatId(get_peer_id(message.peer_id))
                    scheduled[chat_id, message.id] = random_ids[message.id]
                    fingerprints[_get_fingerprint(message)] = self._get_expiry(message)

            await self._remember(fingerprints)

            return await self._collect_message_ids(
                confirmations=confirmations, scheduled=scheduled
            )
        finally:
            del self._deliveries[confirmations]
            if not self._deliveries:
                self._drained.set()

    @staticmethod
    async def _collect_message_ids(
        *, confirmations: asyncio.Queue[DeliveryUpdate], scheduled: dict[tuple[ChatId, int], int]
    ) -> dict[int, MessageId]:
        pending: set[int] = set(scheduled.values())
        sent: dict[int, MessageId] = {}
        while pending:
            update: DeliveryUpdate = await confirmations.get()

            # the updates kurigram catches up on tell a delivered message by its random id
            if isinstance(update, UpdateMessageID):
                if update.random_id in pending:
                    pending.remove(update.random_id)
                    sent[update.random_id] = MessageId(update.id)

                continue

            chat_id: ChatId = ChatId(get_peer_id(update.peer))
            for index, scheduled_id in enumerate(update.messages):
                random_id: int | None = scheduled.get((chat_id, scheduled_id))
                # telegram deletes an inline result once more after confirming it
                if random_id is None or random_id not in pending:
                    continue

                # the owner can call off any item of an album first
                if update.sent_messages is None:
                    raise CalledOffError

                pending.remove(random_id)
                sent[random_id] = MessageId(update.sent_messages[index])

        return sent

    async def _wait_for_deliveries(self, client: Client) -> None:
        del client

        # a delivery can start while the others are awaited
        while self._deliveries:
            await self._drained.wait()

    async def _remember(self, fingerprints: dict[int, datetime]) -> None:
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
                        "fingerprint": fingerprint,
                        "expires_at": expires_at,
                    }
                    for fingerprint, expires_at in fingerprints.items()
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
        elif isinstance(update, UpdateDeleteScheduledMessages | UpdateMessageID):
            for confirmations in self._deliveries:
                confirmations.put_nowait(update)

    async def _is_remembered(self, message: RawMessage) -> bool:
        fingerprint: int = _get_fingerprint(message)
        if any(fingerprint in fingerprints for fingerprints in self._deliveries.values()):
            return True

        async with self._session_maker() as session:
            return (
                await session.get(ScheduledMessageModel, (self._account_id, fingerprint))
                is not None
            )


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
            _logger.info("the owner is active, sending at once")
            # telegram answers a sent text with its id alone, and the rest with the full updates
            result: Updates | UpdateShortSentMessage = cast(
                Updates | UpdateShortSentMessage, await self._client.invoke(query)
            )
            self._presence.mark_shown()

            return self._read_message_ids(query=query, result=result)

        _logger.info("the owner is away, sending on schedule")
        query.schedule_date = int(self._client.server_time) + self._DELAY

        return await self._tracker.wait_for_delivery(self._client.invoke(query))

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
