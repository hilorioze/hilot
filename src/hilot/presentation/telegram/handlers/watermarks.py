from dishka import FromDishka
from pyrogram import Client
from pyrogram.types import Message

from hilot.application.watermarks.request_check import (
    RequestWatermarkCheck,
    RequestWatermarkCheckDTO,
)
from hilot.domain.value_objects.message import AccountId
from hilot.infrastructure.telegram.parsing import parse_content
from hilot.presentation.telegram.filters import CALLER, WATERMARK_COMMAND
from hilot.presentation.telegram.parsing import parse_source
from hilot.presentation.telegram.router import Router

router: Router = Router()


# the command checks the media or the links of its own message, or else of the nearest message down its replies with any
@router.on_message(CALLER & WATERMARK_COMMAND)
async def request_watermark_check(
    _: Client,
    message: Message,
    interactor: FromDishka[RequestWatermarkCheck],
    account_id: FromDishka[AccountId],
) -> None:
    await interactor(
        RequestWatermarkCheckDTO(
            source=parse_source(message=message, account_id=account_id),
            content=parse_content(message),
        )
    )
