from dishka import FromDishka
from pyrogram import Client, filters
from pyrogram.types import Message

from hilot.application.media.request_download import RequestDownload, RequestDownloadDTO
from hilot.domain.value_objects.download import DownloadTrigger
from hilot.domain.value_objects.message import AccountId
from hilot.infrastructure.telegram.parsing import parse_content
from hilot.presentation.telegram.filters import CALLER, COMMAND, BotChatFilter
from hilot.presentation.telegram.parsing import parse_source
from hilot.presentation.telegram.router import Router

router: Router = Router()


# the command goes before the links, as only the first matching handler runs
# the command downloads the links of its own message, or else of the nearest message down its replies with any
@router.on_message(CALLER & filters.command(["dl", "download"], prefixes="."))
async def request_download_by_command(
    _: Client,
    message: Message,
    interactor: FromDishka[RequestDownload],
    account_id: FromDishka[AccountId],
) -> None:
    await interactor(
        RequestDownloadDTO(
            source=parse_source(message=message, account_id=account_id),
            trigger=DownloadTrigger.COMMAND,
            content=parse_content(message),
        )
    )


# the commands of other userbots take links too
@router.on_message(
    (filters.text | filters.caption) & ~COMMAND & ~BotChatFilter() & (filters.me | filters.private)
)
async def request_download(
    _: Client,
    message: Message,
    interactor: FromDishka[RequestDownload],
    account_id: FromDishka[AccountId],
) -> None:
    await interactor(
        RequestDownloadDTO(
            source=parse_source(message=message, account_id=account_id),
            trigger=DownloadTrigger.LINK,
            content=parse_content(message),
        )
    )
