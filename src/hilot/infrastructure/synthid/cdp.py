import asyncio
import itertools
from collections.abc import AsyncGenerator, Callable, Coroutine
from contextlib import asynccontextmanager, suppress
from typing import Any, ClassVar

from aiohttp import ClientSession, ClientWebSocketResponse, WSMsgType

type EventHandler = Callable[[dict[str, Any]], Coroutine[Any, Any, None]]


class CDPError(Exception):
    pass


class BrowserClosedError(CDPError):
    pass


# a connection to a browser over the chrome devtools protocol, with flat sessions of its targets
class CDPConnection:
    # a hung page never answers
    _TIMEOUT: ClassVar[float] = 30

    def __init__(self, websocket: ClientWebSocketResponse) -> None:
        self._websocket: ClientWebSocketResponse = websocket
        self._ids: itertools.count[int] = itertools.count(1)
        self._responses: dict[int, asyncio.Future[dict[str, Any]]] = {}
        # an event of a target's session goes to the handlers of that session
        self._handlers: dict[tuple[str, str | None], EventHandler] = {}

        # an event handler sends commands itself, so it runs apart from the reading
        self._handler_tasks: set[asyncio.Task[None]] = set()

        self._reading: asyncio.Task[None] = asyncio.create_task(self._read())

    @classmethod
    @asynccontextmanager
    async def open(cls, *, session: ClientSession, url: str) -> AsyncGenerator[CDPConnection]:
        async with session.get(f"{url}/json/version", raise_for_status=True) as response:
            version: dict[str, Any] = await response.json()

        # a response of the network domain can be as big as its body
        async with session.ws_connect(
            version["webSocketDebuggerUrl"], max_msg_size=0
        ) as websocket:
            connection: CDPConnection = cls(websocket)

            try:
                yield connection
            finally:
                connection._reading.cancel()

                # a lost connection raises its error
                with suppress(asyncio.CancelledError):
                    await connection._reading

    def on(self, method: str, handler: EventHandler, *, session_id: str | None = None) -> None:
        self._handlers[method, session_id] = handler

    def off(self, method: str, *, session_id: str | None = None) -> None:
        del self._handlers[method, session_id]

    def add_close_callback(self, callback: Callable[[], None]) -> None:
        self._reading.add_done_callback(lambda _: callback())

    async def send(
        self, method: str, params: dict[str, Any] | None = None, *, session_id: str | None = None
    ) -> dict[str, Any]:
        if self._reading.done():
            raise BrowserClosedError

        message_id: int = next(self._ids)
        response: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
        self._responses[message_id] = response

        message: dict[str, Any] = {"id": message_id, "method": method, "params": params or {}}

        if session_id is not None:
            message["sessionId"] = session_id

        async with asyncio.timeout(self._TIMEOUT):
            await self._websocket.send_json(message)

            return await response

    async def _read(self) -> None:
        try:
            await self._dispatch()
        finally:
            for response in self._responses.values():
                if not response.done():
                    response.set_exception(BrowserClosedError())

    async def _dispatch(self) -> None:
        async for message in self._websocket:
            if message.type != WSMsgType.TEXT:
                break

            data: dict[str, Any] = message.json()

            if "id" in data:
                response: asyncio.Future[dict[str, Any]] = self._responses.pop(data["id"])

                # the browser still answers a command whose sender timed out
                if response.cancelled():
                    continue

                if "error" in data:
                    response.set_exception(CDPError(data["error"]["message"]))
                else:
                    response.set_result(data["result"])
            elif (
                handler := self._handlers.get((data["method"], data.get("sessionId")))
            ) is not None:
                task: asyncio.Task[None] = asyncio.create_task(handler(data["params"]))
                self._handler_tasks.add(task)
                task.add_done_callback(self._handler_tasks.discard)

        # the browser went away, so nothing can be done without it
        raise BrowserClosedError
