from typing import cast

from pyrogram import Client
from pyrogram.raw.base.user import User
from pyrogram.raw.functions.users.get_users import GetUsers
from pyrogram.raw.types.input_user_self import InputUserSelf
from pyrogram.raw.types.user import User as RawUser
from pyrogram.raw.types.user_status_online import UserStatusOnline


# the account is online while one of its other clients is
async def is_online(client: Client) -> bool:
    users: list[User] = await client.invoke(GetUsers(id=[InputUserSelf()]))

    return isinstance(cast(RawUser, users[0]).status, UserStatusOnline)
