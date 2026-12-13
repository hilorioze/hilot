from dishka import FromDishka
from pyrogram import Client, filters
from pyrogram.types import Message, User

from hilot.application.commands.read import ReadCommand, ReadCommandDTO, ReadReceivedCommands
from hilot.domain.value_objects.message import AccountId
from hilot.presentation.telegram.filters import CALLER, KNOWN_COMMAND, OWN_ONLINE
from hilot.presentation.telegram.parsing import parse_source
from hilot.presentation.telegram.router import Router

router: Router = Router()


# a group of its own runs it after the handler of the command
@router.on_message(CALLER & ~filters.me & KNOWN_COMMAND, group=1)
async def read_command(
    _: Client,
    message: Message,
    interactor: FromDishka[ReadCommand],
    account_id: FromDishka[AccountId],
) -> None:
    await interactor(ReadCommandDTO(source=parse_source(message=message, account_id=account_id)))


@router.on_user_status(OWN_ONLINE)
async def read_received_commands(
    _: Client, __: User, interactor: FromDishka[ReadReceivedCommands]
) -> None:
    await interactor()
