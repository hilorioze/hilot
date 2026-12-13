from collections.abc import Callable, Coroutine
from typing import Any, Concatenate

from dishka import AsyncContainer
from pyrogram import Client
from pyrogram.filters import Filter
from pyrogram.handlers import MessageHandler, UserStatusHandler
from pyrogram.types import Message, User

from .injection import inject

type MessageCallback = Callable[Concatenate[Client, Message, ...], Coroutine[Any, Any, None]]
type UserStatusCallback = Callable[Concatenate[Client, User, ...], Coroutine[Any, Any, None]]


# kurigram's decorators need the client at import time; collect the handlers and add them once the container creates it
class Router:
    def __init__(self) -> None:
        self._message_handlers: list[tuple[MessageCallback, Filter, int]] = []
        self._user_status_handlers: list[tuple[UserStatusCallback, Filter]] = []
        self._routers: list[Router] = []

    # only the first matching handler of a group handles a message, and the groups run in order
    def on_message(
        self, filters: Filter, *, group: int = 0
    ) -> Callable[[MessageCallback], MessageCallback]:
        def decorator(callback: MessageCallback) -> MessageCallback:
            self._message_handlers.append((callback, filters, group))

            return callback

        return decorator

    def on_user_status(
        self, filters: Filter
    ) -> Callable[[UserStatusCallback], UserStatusCallback]:
        def decorator(callback: UserStatusCallback) -> UserStatusCallback:
            self._user_status_handlers.append((callback, filters))

            return callback

        return decorator

    def include_router(self, router: Router) -> None:
        self._routers.append(router)

    def register(self, *, client: Client, container: AsyncContainer, filters: Filter) -> None:
        # `filters` apply to every message handler of the router and of the included ones on top of their own
        for callback, handler_filters, group in self._message_handlers:
            message_handler: MessageHandler = MessageHandler(
                inject(func=callback, container=container), handler_filters & filters
            )

            client.add_handler(message_handler, group)

        for callback, handler_filters in self._user_status_handlers:
            user_status_handler: UserStatusHandler = UserStatusHandler(
                inject(func=callback, container=container), handler_filters
            )

            client.add_handler(user_status_handler)

        for router in self._routers:
            router.register(client=client, container=container, filters=filters)
