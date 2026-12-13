from typing import ClassVar, cast, override

from pyrogram import Client
from pyrogram.handlers import StartHandler
from pyrogram.raw.base.user import User
from pyrogram.raw.base.user_status import UserStatus
from pyrogram.raw.functions.users.get_users import GetUsers
from pyrogram.raw.types.input_user_self import InputUserSelf
from pyrogram.raw.types.user import User as RawUser
from pyrogram.raw.types.user_status_offline import UserStatusOffline
from pyrogram.raw.types.user_status_online import UserStatusOnline

from hilot.domain.interfaces.adapters.messenger import OwnerActivityReader


# sending a message or reading a chat shows the account online and moves its "last seen", the rest of its actions don't
class AccountPresence(OwnerActivityReader):
    # telegram keeps the account online for up to 8s after its own send
    _OWN_TRACE: ClassVar[float] = 15
    # "last seen" shows minutes only
    _RECENT: ClassVar[float] = 60

    def __init__(self, *, client: Client) -> None:
        self._client: Client = client
        self._shown_at: float = client.server_time
        self._owner_seen_at: float = 0

    def register(self, client: Client) -> None:
        # the process before a restart could have shown the account a moment ago
        client.add_handler(StartHandler(self._mark_started))

    # an action in sight shows nothing new while the owner is online or was a minute ago
    @override
    async def is_owner_active(self) -> bool:
        users: list[User] = await self._client.invoke(GetUsers(id=[InputUserSelf()]))
        # the account's own status ignores the privacy settings and is always there
        status: UserStatus | None = cast(RawUser, users[0]).status
        now: float = self._client.server_time

        seen_at: float = (
            now
            if isinstance(status, UserStatusOnline)
            else cast(UserStatusOffline, status).was_online
        )

        # the status right after the account's own action tells nothing about the owner, so the owner's last activity is kept
        if seen_at > self._shown_at + self._OWN_TRACE:
            self._owner_seen_at = max(self._owner_seen_at, seen_at)

        return now - self._owner_seen_at < self._RECENT

    def mark_shown(self) -> None:
        self._shown_at = self._client.server_time

    async def _mark_started(self, client: Client) -> None:
        del client

        self.mark_shown()
