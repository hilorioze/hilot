from dataclasses import dataclass
from enum import StrEnum


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckIn:
    bot: str
    command: str

    # the callback data of the buttons, pressed one after another
    buttons: list[str]


class BotChatState(StrEnum):
    NOT_STARTED = "not_started"
    STARTED = "started"
    BLOCKED = "blocked"
