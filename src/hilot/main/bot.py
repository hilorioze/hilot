import asyncio
from zoneinfo import ZoneInfo

from dishka import (
    AsyncContainer,
    Provider,
    Scope,
    make_async_container,
    provide,
    provide_all,
)
from pyrogram import Client

from hilot.application.accounts.running import MarkAccountRunning, RunningAccountCheck
from hilot.application.check_ins.check_in import RunCheckIn
from hilot.application.commands.read import CommandReader, ReadCommand, ReadReceivedCommands
from hilot.application.commands.reply_chain import ReplyChain
from hilot.application.media.deliver import DeliverMedia
from hilot.application.media.links import SupportedLinkFinder
from hilot.application.media.postpone import PostponeMedia
from hilot.application.media.report_failure import ReportFailure
from hilot.application.media.request_download import RequestDownload
from hilot.application.media.status import RequestStatus
from hilot.application.transcriptions.reply import ReplyTranscription
from hilot.application.transcriptions.request import RequestTranscription
from hilot.application.watermarks.reply import ReplyWatermarkCheck
from hilot.application.watermarks.request_check import RequestWatermarkCheck
from hilot.domain.value_objects.check_in import CheckIn
from hilot.domain.value_objects.message import AccountId
from hilot.infrastructure.queue.routes import (
    Route,
    get_delivery_route,
    get_download_postponement_route,
    get_transcode_postponement_route,
    get_transcription_reply_route,
    get_watermark_reply_route,
)
from hilot.infrastructure.telegram.account_status import AccountPresence
from hilot.infrastructure.telegram.authorization import Authorization
from hilot.presentation.schedule.check_ins import run_check_ins
from hilot.presentation.schedule.running import mark_running
from hilot.presentation.taskiq.media import deliver_media, postpone_download, postpone_transcode
from hilot.presentation.taskiq.transcriptions import reply_transcription
from hilot.presentation.taskiq.watermarks import reply_watermark_check

from .config.database import DatabaseConfig
from .config.encryption import EncryptionConfig
from .config.inline_bot import InlineBotConfig
from .config.loader import load_config
from .config.nats import NATSConfig
from .config.s3 import S3Config
from .config.schemas import BotSchema
from .config.telegram import TelegramConfig
from .config.worker import BotConfig
from .di.database import DatabaseProvider
from .di.encryption import EncryptionProvider
from .di.extractors import LinkMatcherProvider
from .di.formatters import FormatterProvider
from .di.handlers import HandlerProvider
from .di.http import RedirectReaderProvider
from .di.inline_bot import InlineBotProvider
from .di.media import TelegramFileHashProvider, WorkspaceProvider
from .di.queue import QueueProvider
from .di.s3 import S3Provider
from .di.telegram import MessengerProvider, SessionProvider, TelegramProvider
from .di.transcriptions import CachedTranscriptProvider
from .di.watermarks import CachedWatermarkCheckProvider, DetectableMediaMatcherProvider
from .worker import configure_logging, create_shutdown_event, run_worker


class _InteractorProvider(Provider):
    scope = Scope.REQUEST

    reply_chain = provide(ReplyChain)
    link_finder = provide(SupportedLinkFinder)
    request_status = provide(RequestStatus)
    running_account_check = provide(RunningAccountCheck)
    command_reader = provide(CommandReader)

    interactors = provide_all(
        RequestDownload,
        PostponeMedia,
        ReportFailure,
        DeliverMedia,
        RequestWatermarkCheck,
        ReplyWatermarkCheck,
        RequestTranscription,
        ReplyTranscription,
        RunCheckIn,
        MarkAccountRunning,
        ReadCommand,
        ReadReceivedCommands,
    )


async def run() -> None:
    schema: BotSchema = load_config(schema=BotSchema, secrets_scope="bot")
    authorization: Authorization = Authorization.parse(schema.session_string.get_secret_value())
    account_id: AccountId = AccountId(authorization.user_id)

    container: AsyncContainer = make_async_container(
        DatabaseProvider(),
        EncryptionProvider(),
        S3Provider(),
        QueueProvider(),
        SessionProvider(),
        TelegramProvider(),
        MessengerProvider(),
        InlineBotProvider(),
        HandlerProvider(),
        FormatterProvider(),
        LinkMatcherProvider(),
        RedirectReaderProvider(),
        DetectableMediaMatcherProvider(),
        WorkspaceProvider(),
        TelegramFileHashProvider(),
        CachedWatermarkCheckProvider(),
        CachedTranscriptProvider(),
        _InteractorProvider(),
        context={
            DatabaseConfig: schema.database,
            EncryptionConfig: schema.encryption,
            S3Config: schema.s3,
            NATSConfig: schema.nats,
            # the file ids of the uploads belong to the account, so only its bot delivers them
            Route: get_delivery_route(account_id),
            Authorization: authorization,
            TelegramConfig: schema.telegram,
            InlineBotConfig: schema.inline_bot,
            BotConfig: schema.bot,
        },
    )

    client: Client = await container.get(Client)
    # the presence needs the built client, so it joins the handlers here, still before the client starts
    presence: AccountPresence = await container.get(AccountPresence)
    presence.register()

    async with client, asyncio.TaskGroup() as group:
        # the bots of the other accounts leave this account's messages to it while it catches up on them after a restart
        running_task: asyncio.Task[None] = group.create_task(
            mark_running(container=container, catch_up_period=schema.bot.max_message_age)
        )
        check_in_tasks: list[asyncio.Task[None]] = [
            group.create_task(
                run_check_ins(
                    container=container,
                    check_in=CheckIn(
                        bot=config.bot, command=config.command, buttons=config.buttons
                    ),
                    start=config.start,
                    end=config.end,
                    timezone=ZoneInfo(schema.telegram.timezone),
                )
            )
            for config in schema.bot.check_ins
        ]

        await run_worker(
            container=container,
            config=schema.bot,
            tasks={
                get_download_postponement_route(account_id): postpone_download,
                get_transcode_postponement_route(account_id): postpone_transcode,
                get_delivery_route(account_id): deliver_media,
                get_watermark_reply_route(account_id): reply_watermark_check,
                get_transcription_reply_route(account_id): reply_transcription,
            },
            shutdown=create_shutdown_event(),
        )

        # the check-ins and the marks never finish; stop them with the worker
        running_task.cancel()
        for task in check_in_tasks:
            task.cancel()

    await container.close()


def main() -> None:
    configure_logging()

    asyncio.run(run())


if __name__ == "__main__":
    main()
