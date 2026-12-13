from dishka import AnyOf, Provider, Scope, from_context, provide
from pyrogram import Client
from pyrogram.raw.all import layer
from pyrogram.storage.storage import Storage
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hilot.domain.interfaces.adapters.chat_bot import ChatBot
from hilot.domain.interfaces.adapters.messenger import (
    CaptionLimitReader,
    ChatReader,
    CommandAnswerer,
    MediaAttacher,
    MediaRefresher,
    MediaSender,
    MediaUploader,
    MessageContentReader,
    MessageDeleter,
    MessageLinkReader,
    MessageMediaReader,
    MessageReader,
    OwnerActivityReader,
    ProgressIndicator,
    StatusAnnouncer,
    StatusReplier,
    TextEditor,
    TextFileReplier,
    TextLimitReader,
    TextReplier,
    TextSender,
    UploadLimitReader,
)
from hilot.domain.interfaces.adapters.text_measurer import TextMeasurer
from hilot.domain.value_objects.message import AccountId
from hilot.infrastructure.telegram.account_status import AccountPresence
from hilot.infrastructure.telegram.authorization import Authorization
from hilot.infrastructure.telegram.chat_bot import KurigramChatBot
from hilot.infrastructure.telegram.client import create_client
from hilot.infrastructure.telegram.messenger import KurigramMessenger
from hilot.infrastructure.telegram.scheduled_messages import (
    MessageSender,
    ScheduledMessageTracker,
)
from hilot.infrastructure.telegram.storage import SQLStorage
from hilot.infrastructure.telegram.text_measurer import TelegramTextMeasurer
from hilot.main.config.telegram import TelegramConfig
from hilot.main.config.worker import BotConfig
from hilot.presentation.telegram.command_answerer import ChatCommandAnswerer
from hilot.presentation.telegram.status_announcer import ChatStatusAnnouncer


class SessionProvider(Provider):
    authorization = from_context(provides=Authorization, scope=Scope.APP)

    @provide(scope=Scope.APP)
    def get_account_id(self, authorization: Authorization) -> AccountId:
        return AccountId(authorization.user_id)

    storage = provide(SQLStorage, provides=Storage, scope=Scope.APP)


class TelegramProvider(Provider):
    config = from_context(provides=TelegramConfig, scope=Scope.APP)

    @provide(scope=Scope.APP)
    def get_client(self, *, config: TelegramConfig, storage: Storage) -> Client:
        return create_client(
            api_id=config.api_id,
            api_hash=config.api_hash,
            # the version that talks the layer of kurigram; android skips some layers, then the newest before it
            app_version=config.app_versions[
                max(app_layer for app_layer in config.app_versions if app_layer <= layer)
            ],
            package_id=config.package_id,
            certificate_fingerprint=config.certificate_fingerprint,
            installer=config.installer,
            test_mode=config.test_mode,
            device_model=config.device_model,
            system_version=config.system_version,
            perf_cat=config.perf_cat,
            lang_code=config.lang_code,
            system_lang_code=config.system_lang_code,
            timezone=config.timezone,
            storage=storage,
        )

    text_measurer = provide(TelegramTextMeasurer, provides=TextMeasurer, scope=Scope.APP)


# the account sends on schedule, which needs the database and the handlers' age limit
class MessengerProvider(Provider):
    @provide(scope=Scope.APP)
    def get_scheduled_message_tracker(
        self,
        *,
        session_maker: async_sessionmaker[AsyncSession],
        account_id: AccountId,
        config: BotConfig,
    ) -> ScheduledMessageTracker:
        return ScheduledMessageTracker(
            session_maker=session_maker,
            account_id=account_id,
            max_message_age=config.max_message_age,
        )

    presence = provide(
        AccountPresence, provides=AnyOf[AccountPresence, OwnerActivityReader], scope=Scope.APP
    )

    message_sender = provide(MessageSender, scope=Scope.APP)

    chat_bot = provide(KurigramChatBot, provides=ChatBot, scope=Scope.APP)

    messenger = provide(
        KurigramMessenger,
        provides=AnyOf[
            ProgressIndicator,
            MessageReader,
            MessageContentReader,
            MessageMediaReader,
            UploadLimitReader,
            CaptionLimitReader,
            TextLimitReader,
            MediaUploader,
            MediaSender,
            MediaAttacher,
            MediaRefresher,
            TextSender,
            MessageLinkReader,
            TextEditor,
            TextReplier,
            TextFileReplier,
            StatusReplier,
            MessageDeleter,
            ChatReader,
        ],
        scope=Scope.APP,
    )

    command_answerer = provide(ChatCommandAnswerer, provides=CommandAnswerer, scope=Scope.APP)

    status_announcer = provide(ChatStatusAnnouncer, provides=StatusAnnouncer, scope=Scope.APP)
