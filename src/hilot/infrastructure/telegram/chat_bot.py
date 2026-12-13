import asyncio
from typing import ClassVar, cast, override

from pyrogram import Client, types
from pyrogram.raw.base.input_dialog_peer import InputDialogPeer as BaseInputDialogPeer
from pyrogram.raw.functions.contacts.block import Block
from pyrogram.raw.functions.contacts.unblock import Unblock
from pyrogram.raw.functions.messages.get_peer_dialogs import GetPeerDialogs
from pyrogram.raw.functions.messages.send_message import SendMessage
from pyrogram.raw.functions.users.get_full_user import GetFullUser
from pyrogram.raw.types.input_dialog_peer import InputDialogPeer
from pyrogram.raw.types.input_peer_user import InputPeerUser
from pyrogram.raw.types.input_user import InputUser
from pyrogram.raw.types.messages.peer_dialogs import PeerDialogs
from pyrogram.raw.types.users.user_full import UserFull

from hilot.domain.errors.messenger import ButtonNotFoundError
from hilot.domain.interfaces.adapters.chat_bot import ChatBot
from hilot.domain.value_objects.check_in import BotChatState
from hilot.domain.value_objects.message import MessageId

from .account_status import AccountPresence
from .scheduled_messages import MessageSender


class KurigramChatBot(ChatBot):
    _REPLY_ATTEMPTS: ClassVar[int] = 30
    _REPLY_INTERVAL: ClassVar[float] = 1

    def __init__(
        self, *, client: Client, sender: MessageSender, presence: AccountPresence
    ) -> None:
        self._client: Client = client
        self._sender: MessageSender = sender
        self._presence: AccountPresence = presence

    @override
    async def get_state(self, bot: str) -> BotChatState:
        peer: InputPeerUser = await self._resolve_bot(bot)
        dialog_peers: list[BaseInputDialogPeer] = [InputDialogPeer(peer=peer)]

        dialogs: PeerDialogs = await self._client.invoke(GetPeerDialogs(peers=dialog_peers))
        user: UserFull = await self._client.invoke(
            GetFullUser(id=InputUser(user_id=peer.user_id, access_hash=peer.access_hash))
        )

        # telegram answers with an empty dialog for a bot the account has never started
        if not dialogs.messages:
            return BotChatState.NOT_STARTED

        return BotChatState.BLOCKED if user.full_user.blocked else BotChatState.STARTED

    @override
    async def block(self, bot: str) -> None:
        await self._client.invoke(Block(id=await self._resolve_bot(bot)))

    @override
    async def unblock(self, bot: str) -> None:
        await self._client.invoke(Unblock(id=await self._resolve_bot(bot)))

    @override
    async def send_command(self, *, bot: str, command: str) -> MessageId:
        random_id: int = self._client.rnd_id()

        message_ids: dict[int, MessageId] = await self._sender.send(
            SendMessage(peer=await self._resolve_bot(bot), message=command, random_id=random_id)
        )

        return message_ids[random_id]

    @override
    async def press_button(self, *, bot: str, after: MessageId, data: str) -> str:
        message: types.Message = await self._wait_for_button(bot=bot, after=after, data=data)

        answer = await self._client.request_callback_answer(
            chat_id=bot, message_id=message.id, callback_data=data
        )

        return answer.message or ""

    @override
    async def read_messages(self, bot: str) -> None:
        # reading shows the account online, so the replies stay unread while the owner is away
        if await self._presence.is_owner_active():
            await self._client.read_chat_history(bot)
            self._presence.mark_shown()

    async def _resolve_bot(self, bot: str) -> InputPeerUser:
        # a bot is always an `InputPeerUser`; kurigram returns `None` only for a `None` peer id
        return cast(InputPeerUser, await self._client.resolve_peer(bot))

    async def _wait_for_button(self, *, bot: str, after: MessageId, data: str) -> types.Message:
        for _ in range(self._REPLY_ATTEMPTS):
            async for message in self._client.get_chat_history(bot, limit=5):
                if message.id <= after:
                    break

                if not message.outgoing and self._has_button(message=message, data=data):
                    return message

            await asyncio.sleep(self._REPLY_INTERVAL)

        raise ButtonNotFoundError

    @staticmethod
    def _has_button(*, message: types.Message, data: str) -> bool:
        if not isinstance(message.reply_markup, types.InlineKeyboardMarkup):
            return False

        return any(
            button.callback_data == data
            for row in message.reply_markup.inline_keyboard
            for button in row
        )
