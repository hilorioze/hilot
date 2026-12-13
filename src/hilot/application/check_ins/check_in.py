import asyncio
import random
from dataclasses import dataclass

from hilot.domain.interfaces.adapters.chat_bot import ChatBot
from hilot.domain.value_objects.check_in import BotChatState, CheckIn
from hilot.domain.value_objects.message import MessageId

# random pauses between the presses hide the automation from the bot
_MIN_PAUSE: float = 2
_MAX_PAUSE: float = 8


@dataclass(frozen=True, slots=True, kw_only=True)
class RunCheckInDTO:
    check_in: CheckIn


class RunCheckIn:
    def __init__(self, *, chat_bot: ChatBot) -> None:
        self._chat_bot: ChatBot = chat_bot

    async def __call__(self, data: RunCheckInDTO) -> str | None:
        state: BotChatState = await self._chat_bot.get_state(data.check_in.bot)

        if state is BotChatState.NOT_STARTED:
            return None

        # a blocked bot can't send its broadcasts, so it's unblocked only for the check-in
        if state is BotChatState.BLOCKED:
            await self._chat_bot.unblock(data.check_in.bot)

        try:
            return await self._check_in(data.check_in)
        # a check-in that fails blocks the bot back too
        finally:
            if state is BotChatState.BLOCKED:
                await self._chat_bot.block(data.check_in.bot)

    async def _check_in(self, check_in: CheckIn) -> str:
        message_id: MessageId = await self._chat_bot.send_command(
            bot=check_in.bot, command=check_in.command
        )
        answer: str = ""

        for button in check_in.buttons:
            await asyncio.sleep(random.uniform(_MIN_PAUSE, _MAX_PAUSE))  # noqa: S311  # a pause, not a secret

            answer = await self._chat_bot.press_button(
                bot=check_in.bot, after=message_id, data=button
            )

        # don't leave unread replies in the chat
        await self._chat_bot.read_messages(check_in.bot)

        return answer
