import asyncio
import io
import mimetypes
from collections.abc import Generator, Sequence
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import ClassVar, cast, override

from pyrogram import Client, types
from pyrogram.errors import (
    ChannelPrivate,
    FileReferenceExpired,
    MessageNotModified,
    ReactionInvalid,
)
from pyrogram.file_id import FileId as DecodedFileId
from pyrogram.file_id import FileType
from pyrogram.raw.base.document_attribute import DocumentAttribute
from pyrogram.raw.base.input_dialog_peer import InputDialogPeer as BaseInputDialogPeer
from pyrogram.raw.base.input_file import InputFile
from pyrogram.raw.base.input_media import InputMedia
from pyrogram.raw.base.input_peer import InputPeer
from pyrogram.raw.base.message_entity import MessageEntity
from pyrogram.raw.base.message_media import MessageMedia
from pyrogram.raw.functions.messages.edit_message import EditMessage
from pyrogram.raw.functions.messages.get_peer_dialogs import GetPeerDialogs
from pyrogram.raw.functions.messages.send_media import SendMedia
from pyrogram.raw.functions.messages.send_message import SendMessage
from pyrogram.raw.functions.messages.send_multi_media import SendMultiMedia
from pyrogram.raw.functions.messages.set_typing import SetTyping
from pyrogram.raw.functions.messages.upload_media import UploadMedia
from pyrogram.raw.types.dialog import Dialog
from pyrogram.raw.types.document import Document
from pyrogram.raw.types.document_attribute_audio import DocumentAttributeAudio
from pyrogram.raw.types.document_attribute_filename import DocumentAttributeFilename
from pyrogram.raw.types.document_attribute_video import DocumentAttributeVideo
from pyrogram.raw.types.input_dialog_peer import InputDialogPeer
from pyrogram.raw.types.input_media_uploaded_document import InputMediaUploadedDocument
from pyrogram.raw.types.input_media_uploaded_photo import InputMediaUploadedPhoto
from pyrogram.raw.types.input_reply_to_message import InputReplyToMessage
from pyrogram.raw.types.input_single_media import InputSingleMedia
from pyrogram.raw.types.message import Message as RawMessage
from pyrogram.raw.types.message_entity_blockquote import MessageEntityBlockquote
from pyrogram.raw.types.message_entity_bold import MessageEntityBold
from pyrogram.raw.types.message_entity_text_url import MessageEntityTextUrl
from pyrogram.raw.types.message_media_document import MessageMediaDocument
from pyrogram.raw.types.message_media_photo import MessageMediaPhoto
from pyrogram.raw.types.message_media_web_page import MessageMediaWebPage
from pyrogram.raw.types.messages.peer_dialogs import PeerDialogs
from pyrogram.raw.types.photo import Photo
from pyrogram.raw.types.send_message_upload_document_action import (
    SendMessageUploadDocumentAction,
)
from pyrogram.raw.types.send_message_upload_photo_action import SendMessageUploadPhotoAction
from pyrogram.raw.types.send_message_upload_video_action import SendMessageUploadVideoAction
from pyrogram.utils import get_input_media_from_file_id, get_raw_peer_id

from hilot.domain.entities.cached_file import CachedFile
from hilot.domain.errors.messenger import (
    AlreadySentError,
    CalledOffError,
    FileReferenceExpiredError,
    MessageGoneError,
)
from hilot.domain.interfaces.adapters.messenger import (
    CaptionLimitReader,
    ChatReader,
    MediaAttacher,
    MediaRefresher,
    MediaSender,
    MediaUploader,
    MessageContentReader,
    MessageDeleter,
    MessageLinkReader,
    MessageMediaReader,
    MessageReader,
    ProgressIndicator,
    StatusReplier,
    TextEditor,
    TextFileReplier,
    TextLimitReader,
    TextReplier,
    TextSender,
    UploadLimitReader,
)
from hilot.domain.value_objects.media import (
    AttachedMedia,
    FileId,
    MediaKind,
    OutgoingMedia,
    StoredMedia,
)
from hilot.domain.value_objects.message import (
    ChatId,
    ChatKind,
    ContentLocation,
    Link,
    MessageContent,
    MessageId,
    SourceMessage,
)
from hilot.domain.value_objects.text import RichText, TextStyle

from .account_status import AccountPresence
from .parsing import count_utf16, parse_attached_media, parse_content, parse_external_copy
from .random_id import ANSWER_PART, STATUS_PART, get_random_id
from .scheduled_messages import MessageSender


class KurigramMessenger(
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
):
    _PROGRESS_REACTION: ClassVar[str] = "👀"

    _DOCUMENT_FILE_TYPES: ClassVar[dict[MediaKind, FileType]] = {
        MediaKind.VIDEO: FileType.VIDEO,
        MediaKind.AUDIO: FileType.AUDIO,
    }

    _UPLOAD_ACTIONS: ClassVar[
        dict[
            MediaKind,
            type[
                SendMessageUploadPhotoAction
                | SendMessageUploadVideoAction
                | SendMessageUploadDocumentAction
            ],
        ]
    ] = {
        MediaKind.PHOTO: SendMessageUploadPhotoAction,
        MediaKind.VIDEO: SendMessageUploadVideoAction,
        # an official client sends audio files as documents, voice messages have their own action
        MediaKind.AUDIO: SendMessageUploadDocumentAction,
    }

    # telegram shows a chat action for about 5 seconds, so it's repeated while the upload lasts
    _UPLOAD_ACTION_INTERVAL: ClassVar[float] = 4

    def __init__(
        self, *, client: Client, sender: MessageSender, presence: AccountPresence
    ) -> None:
        self._client: Client = client
        self._sender: MessageSender = sender
        self._presence: AccountPresence = presence

    @override
    async def show_progress(self, source: SourceMessage) -> None:
        # the owner can put the reaction on or take it off from another client, and telegram refuses an unchanged one;
        # a group can leave the reaction out of the ones it allows
        with suppress(MessageNotModified, ReactionInvalid):
            await self._client.send_reaction(
                chat_id=source.chat_id, message_id=source.message_id, emoji=self._PROGRESS_REACTION
            )

    @override
    async def hide_progress(self, source: SourceMessage) -> None:
        # a deleted message takes the reaction with it
        try:
            message: types.Message = await self._get_message(
                chat_id=source.chat_id, message_id=source.message_id, replies=0
            )
        except MessageGoneError:
            return

        chosen: list[types.Reaction] = self._find_chosen_reactions(message)

        # the owner can replace the reaction or take it off from another client
        if all(reaction.emoji != self._PROGRESS_REACTION for reaction in chosen):
            return

        # telegram replaces every reaction of the account at once, so the owner's ones are sent again
        remaining: list[int | str] = [
            # kurigram takes a custom emoji by its document id as a number
            int(reaction.custom_emoji_id)
            if reaction.custom_emoji_id
            else cast(str, reaction.emoji)
            for reaction in chosen
            if reaction.emoji != self._PROGRESS_REACTION
        ]

        # another delivery can remove the reaction after the read
        with suppress(MessageNotModified):
            await self._client.send_reaction(
                chat_id=source.chat_id, message_id=source.message_id, emoji=remaining
            )

    @override
    async def is_called_off(self, *, source: SourceMessage, shows_progress: bool) -> bool:
        try:
            message: types.Message = await self._get_message(
                chat_id=source.chat_id, message_id=source.message_id, replies=0
            )
        except MessageGoneError:
            return True

        # the owner keeps the request with any reaction, the one of its progress or another one put instead
        if not shows_progress or self._find_chosen_reactions(message):
            return False

        # a group can leave the reaction out of the ones it allows, then the request never had it
        return await self._allows_progress_reaction(source)

    @override
    async def read_content(self, location: ContentLocation) -> MessageContent:
        if location.is_external_reply:
            return parse_external_copy(
                await self._get_message(
                    chat_id=location.chat_id, message_id=location.message_id, replies=0
                )
            )

        # the replied message tells where the chain of replies goes on
        return parse_content(
            await self._get_message(
                chat_id=location.chat_id, message_id=location.message_id, replies=1
            )
        )

    @override
    async def read_media(self, location: ContentLocation) -> AttachedMedia | None:
        message: types.Message = await self._get_message(
            chat_id=location.chat_id, message_id=location.message_id, replies=0
        )

        return parse_attached_media(
            message.external_reply if location.is_external_reply else message
        )

    @override
    async def read_album(self, location: ContentLocation) -> list[AttachedMedia]:
        message: types.Message = await self._get_message(
            chat_id=location.chat_id, message_id=location.message_id, replies=0
        )

        # a reply from another chat carries a copy of one media, without its album
        messages: Sequence[types.Message | types.ExternalReplyInfo | None] = (
            [message.external_reply]
            if location.is_external_reply
            else await self._client.get_media_group(
                chat_id=location.chat_id, message_id=location.message_id
            )
            if message.media_group_id is not None
            else [message]
        )

        return [media for item in messages if (media := parse_attached_media(item)) is not None]

    @override
    async def download_media(self, *, media: AttachedMedia, directory: Path) -> Path:
        return Path(
            cast(
                str,
                await self._client.download_media(media.file_id, file_name=directory / "media"),
            )
        )

    @override
    def get_upload_limit(self) -> int:
        # the limit kurigram's `save_file` checks against
        return (4000 if self._client.me and self._client.me.is_premium else 2000) * 1024 * 1024

    @override
    def get_caption_limit(self) -> int:
        # `caption_length_limit_default` and `caption_length_limit_premium` of telegram's app config
        return 4096 if self._client.me and self._client.me.is_premium else 1024

    @override
    def get_text_limit(self) -> int:
        # `message_length_max` of telegram's app config, the same with premium
        return 4096

    @override
    async def upload_media(
        self, *, chat_id: ChatId, media: StoredMedia, path: Path, shows_progress: bool
    ) -> FileId:
        peer: InputPeer = await self._resolve_peer(chat_id)

        file: InputFile = (
            await self._save_file_showing_progress(peer=peer, kind=media.kind, path=path)
            if shows_progress
            else await self._client.save_file(path)
        )

        uploaded: MessageMedia = await self._client.invoke(
            UploadMedia(
                peer=peer, media=self._create_input_media(media=media, file=file, path=path)
            )
        )

        # telegram returns the photo or the document it was given
        if media.kind == MediaKind.PHOTO:
            photo: Photo = cast(Photo, cast(MessageMediaPhoto, uploaded).photo)

            # kurigram builds the file id of a photo from its largest size and parses it only privately
            return FileId(cast(types.Photo, types.Photo._parse(self._client, photo)).file_id)  # noqa: SLF001

        document: Document = cast(Document, cast(MessageMediaDocument, uploaded).document)

        return FileId(
            DecodedFileId(
                file_type=self._DOCUMENT_FILE_TYPES[media.kind],
                dc_id=document.dc_id,
                media_id=document.id,
                access_hash=document.access_hash,
                file_reference=document.file_reference,
            ).encode()
        )

    @override
    async def send_media(
        self,
        *,
        source: SourceMessage,
        part: int,
        first_index: int,
        media: list[OutgoingMedia],
        reply_to: MessageId,
    ) -> list[MessageId]:
        random_ids: list[int] = [
            get_random_id(source=source, part=part, index=index)
            for index in range(first_index, first_index + len(media))
        ]

        query: SendMedia | SendMultiMedia = await self._create_media_query(
            chat_id=source.chat_id, media=media, random_ids=random_ids, reply_to=reply_to
        )

        with self._translate_errors():
            message_ids: dict[int, MessageId] = await self._sender.send(query)

        return [message_ids[random_id] for random_id in random_ids]

    @override
    async def attach_media(self, *, source: SourceMessage, media: OutgoingMedia) -> None:
        message: RawMessage = cast(
            RawMessage,
            (
                await self._get_message(
                    chat_id=source.chat_id, message_id=source.message_id, replies=0
                )
            ).raw,
        )

        # a redelivered media finds itself already in place
        if message.media is not None and not isinstance(message.media, MessageMediaWebPage):
            raise AlreadySentError

        caption: RichText = cast(RichText, media.caption)

        with self._translate_errors():
            await self._client.invoke(
                EditMessage(
                    peer=await self._resolve_peer(source.chat_id),
                    id=source.message_id,
                    media=get_input_media_from_file_id(media.file_id),
                    message=caption.get_text(),
                    # the text of the message keeps its own formatting at the start of the caption
                    entities=[*(message.entities or []), *(self._create_entities(caption) or [])]
                    or None,
                )
            )

    @override
    async def refresh_media(self, cached_file: CachedFile) -> FileId:
        message: types.Message = await self._get_message(
            chat_id=cached_file.chat_id, message_id=cached_file.message_id, replies=0
        )

        # the media kinds are named like the message attributes holding them
        return FileId(getattr(message, cached_file.kind.value).file_id)

    @override
    async def send_text(
        self, *, source: SourceMessage, part: int, text: str, quote: Link | None
    ) -> None:
        await self._sender.send(
            SendMessage(
                peer=await self._resolve_peer(source.chat_id),
                message=text,
                random_id=get_random_id(source=source, part=part, index=0),
                reply_to=self._create_reply_to(message_id=source.message_id, quote=quote),
                silent=True,
            )
        )

    # `t.me/c/` names a supergroup or a channel by its id without `-100`; the clients open no message of the other chats by it
    @override
    def get_message_link(self, *, chat_id: ChatId, message_id: MessageId) -> str:
        return f"https://t.me/c/{get_raw_peer_id(chat_id)}/{message_id}"

    @override
    async def append_text(self, *, source: SourceMessage, text: RichText) -> None:
        await self._edit_own_text(
            source=source,
            text=RichText.join(separator="\n\n", texts=[RichText.plain(source.text), text])
            if source.text
            else text,
        )

    @override
    async def restore_text(self, source: SourceMessage) -> None:
        await self._edit_own_text(source=source, text=RichText.plain(source.text))

    @override
    async def reply_text(self, *, source: SourceMessage, text: RichText) -> None:
        # the owner can delete an answer while it's scheduled, as after it's sent
        with suppress(CalledOffError):
            await self._sender.send(
                SendMessage(
                    peer=await self._resolve_peer(source.chat_id),
                    message=text.get_text(),
                    random_id=get_random_id(source=source, part=ANSWER_PART, index=0),
                    reply_to=self._create_reply_to(message_id=source.message_id, quote=None),
                    entities=self._create_entities(text),
                    silent=True,
                )
            )

    @override
    async def reply_text_file(self, *, source: SourceMessage, name: str, text: str) -> None:
        file: io.BytesIO = io.BytesIO(text.encode())
        file.name = name

        # the owner can delete an answer while it's scheduled, as after it's sent
        with suppress(CalledOffError):
            await self._sender.send(
                SendMedia(
                    peer=await self._resolve_peer(source.chat_id),
                    media=InputMediaUploadedDocument(
                        file=cast(InputFile, await self._client.save_file(file)),
                        mime_type="text/plain",
                        attributes=[DocumentAttributeFilename(file_name=name)],
                    ),
                    message="",
                    random_id=get_random_id(source=source, part=ANSWER_PART, index=0),
                    reply_to=self._create_reply_to(message_id=source.message_id, quote=None),
                    silent=True,
                )
            )

    @override
    async def reply_status(self, *, source: SourceMessage, text: RichText) -> MessageId:
        random_id: int = get_random_id(source=source, part=STATUS_PART, index=0)

        message_ids: dict[int, MessageId] = await self._sender.send(
            SendMessage(
                peer=await self._resolve_peer(source.chat_id),
                message=text.get_text(),
                random_id=random_id,
                reply_to=self._create_reply_to(message_id=source.message_id, quote=None),
                entities=self._create_entities(text),
                silent=True,
            )
        )

        return message_ids[random_id]

    @override
    async def delete_message(self, *, chat_id: ChatId, message_id: MessageId) -> None:
        await self._client.delete_messages(chat_id=chat_id, message_ids=message_id)

    @override
    async def get_unread_message_ids(self, chat_id: ChatId) -> list[MessageId]:
        # kurigram returns `None` only for a `None` peer id
        peer: InputPeer = cast(InputPeer, await self._client.resolve_peer(chat_id))
        dialog_peers: list[BaseInputDialogPeer] = [InputDialogPeer(peer=peer)]

        dialogs: PeerDialogs = await self._client.invoke(GetPeerDialogs(peers=dialog_peers))
        # a private chat is always a `Dialog`
        dialog: Dialog = cast(Dialog, dialogs.dialogs[0])

        # kurigram takes `min_id` inclusively
        return sorted(
            [
                MessageId(message.id)
                async for message in self._client.get_chat_history(
                    chat_id, min_id=dialog.read_inbox_max_id + 1
                )
                if not message.outgoing
            ]
        )

    @override
    async def read_chat(self, *, chat_id: ChatId, max_message_id: MessageId) -> None:
        await self._client.read_chat_history(chat_id, max_id=max_message_id)
        self._presence.mark_shown()

    # the text of a media message is its caption
    async def _edit_own_text(self, *, source: SourceMessage, text: RichText) -> None:
        try:
            message: RawMessage = cast(
                RawMessage,
                (
                    await self._get_message(
                        chat_id=source.chat_id, message_id=source.message_id, replies=0
                    )
                ).raw,
            )
        # the owner can delete the message in the meantime
        except MessageGoneError:
            return

        # an answer or a status put under the text before goes away with its formatting
        length: int = count_utf16(source.text)
        entities: list[MessageEntity] = [
            entity for entity in message.entities or [] if entity.offset + entity.length <= length
        ]

        # a redelivered answer finds its text already in place
        with suppress(MessageNotModified):
            # kurigram's `edit_message_text` drops the entities it is given
            await self._client.invoke(
                EditMessage(
                    peer=await self._resolve_peer(source.chat_id),
                    id=source.message_id,
                    message=text.get_text(),
                    # the text of the message keeps its own formatting
                    entities=[*entities, *(self._create_entities(text) or [])] or None,
                )
            )

    @classmethod
    def _create_entities(cls, text: RichText) -> list[MessageEntity] | None:
        entities: list[MessageEntity] = []
        # consecutive parts with a style share one entity, which starts at the first of them
        openings: dict[TextStyle, int] = {}
        offset: int = 0

        # telegram measures the entities in utf-16 code units
        for part in text.parts:
            length: int = count_utf16(part.text)

            if part.url is not None:
                entities.append(MessageEntityTextUrl(offset=offset, length=length, url=part.url))

            for style in openings.keys() - part.styles:
                entities.append(
                    cls._create_style_entity(
                        style=style, offset=openings[style], length=offset - openings[style]
                    )
                )
                del openings[style]

            for style in part.styles - openings.keys():
                openings[style] = offset

            offset += length

        entities.extend(
            cls._create_style_entity(style=style, offset=start, length=offset - start)
            for style, start in openings.items()
        )
        entities.sort(key=lambda entity: entity.offset)

        # telegram refuses an empty list as `INPUT_REQUEST_TOO_LONG`
        return entities or None

    @staticmethod
    def _create_style_entity(*, style: TextStyle, offset: int, length: int) -> MessageEntity:
        if style == TextStyle.BOLD:
            return MessageEntityBold(offset=offset, length=length)

        return MessageEntityBlockquote(offset=offset, length=length, collapsed=True)

    async def _save_file_showing_progress(
        self, *, peer: InputPeer, kind: MediaKind, path: Path
    ) -> InputFile:
        percentage: int = 0

        async def track_progress(current: int, total: int) -> None:
            nonlocal percentage
            percentage = current * 100 // total

        async def show_progress() -> None:
            while True:
                await self._client.invoke(
                    SetTyping(peer=peer, action=self._UPLOAD_ACTIONS[kind](progress=percentage))
                )
                await asyncio.sleep(self._UPLOAD_ACTION_INTERVAL)

        async with asyncio.TaskGroup() as group:
            # show the upload percentage in the chat, as an official client does, until the media replaces it
            progress_task: asyncio.Task[None] = group.create_task(show_progress())

            try:
                return await self._client.save_file(path, progress=track_progress)
            finally:
                progress_task.cancel()

    # the account's own reactions carry the order they were put on in
    @staticmethod
    def _find_chosen_reactions(message: types.Message) -> list[types.Reaction]:
        return sorted(
            (
                reaction
                for reaction in (message.reactions.reactions if message.reactions else [])
                if reaction.chosen_order is not None
            ),
            key=lambda reaction: cast(int, reaction.chosen_order),
        )

    async def _allows_progress_reaction(self, source: SourceMessage) -> bool:
        # a chat with a person or a bot takes any reaction
        if source.chat_kind in {ChatKind.PRIVATE, ChatKind.BOT}:
            return True

        # kurigram returns `None` only for a chat the account can no longer see, and it has just read the message there
        chat: types.Chat = cast(types.Chat, await self._client.get_chat(source.chat_id))
        reactions: types.ChatReactions | None = chat.available_reactions

        return reactions is not None and (
            bool(reactions.all_are_enabled)
            or any(
                reaction.emoji == self._PROGRESS_REACTION for reaction in reactions.reactions or []
            )
        )

    async def _get_message(
        self, *, chat_id: ChatId, message_id: MessageId, replies: int
    ) -> types.Message:
        try:
            message: types.Message | None = await self._client.get_messages(
                chat_id=chat_id, message_ids=message_id, replies=replies
            )
        except ChannelPrivate as error:
            raise MessageGoneError from error

        if message is None or message.empty:
            raise MessageGoneError

        return message

    async def _resolve_peer(self, chat_id: ChatId) -> InputPeer:
        # kurigram returns `None` only for a `None` peer id
        return cast(InputPeer, await self._client.resolve_peer(chat_id))

    def _create_input_media(
        self, *, media: StoredMedia, file: InputFile, path: Path
    ) -> InputMedia:
        if media.kind == MediaKind.PHOTO:
            return InputMediaUploadedPhoto(file=file)

        return InputMediaUploadedDocument(
            file=file,
            mime_type=mimetypes.types_map[path.suffix],
            attributes=[
                self._create_media_attribute(media),
                DocumentAttributeFilename(file_name=media.file_name),
            ],
            # telegram turns a video without sound into a gif, which an album refuses with `MEDIA_EMPTY`
            nosound_video=media.kind == MediaKind.VIDEO and media.info.audio_codec is None,
        )

    @staticmethod
    def _create_media_attribute(media: StoredMedia) -> DocumentAttribute:
        # 0 stands for an unknown duration or dimension, as in kurigram's `send_video`
        if media.kind == MediaKind.VIDEO:
            return DocumentAttributeVideo(
                duration=media.info.duration or 0,
                w=media.info.width or 0,
                h=media.info.height or 0,
                supports_streaming=True,
            )

        return DocumentAttributeAudio(
            duration=int(media.info.duration or 0), title=media.title, performer=media.performer
        )

    async def _create_media_query(
        self,
        *,
        chat_id: ChatId,
        media: list[OutgoingMedia],
        random_ids: list[int],
        reply_to: MessageId,
    ) -> SendMedia | SendMultiMedia:
        peer: InputPeer = await self._resolve_peer(chat_id)
        input_reply_to: InputReplyToMessage = self._create_reply_to(
            message_id=reply_to, quote=None
        )

        # a lone media goes out as a plain message, as the official app sends it
        if len(media) == 1:
            return SendMedia(
                peer=peer,
                media=get_input_media_from_file_id(media[0].file_id),
                message=media[0].caption.get_text() if media[0].caption else "",
                random_id=random_ids[0],
                reply_to=input_reply_to,
                entities=self._create_entities(media[0].caption) if media[0].caption else None,
                silent=True,
            )

        return SendMultiMedia(
            peer=peer,
            multi_media=[
                InputSingleMedia(
                    media=get_input_media_from_file_id(item.file_id),
                    random_id=random_id,
                    message=item.caption.get_text() if item.caption else "",
                    entities=self._create_entities(item.caption) if item.caption else None,
                )
                for item, random_id in zip(media, random_ids, strict=True)
            ],
            reply_to=input_reply_to,
            silent=True,
        )

    @staticmethod
    def _create_reply_to(*, message_id: MessageId, quote: Link | None) -> InputReplyToMessage:
        if quote is None:
            return InputReplyToMessage(reply_to_msg_id=message_id)

        return InputReplyToMessage(
            reply_to_msg_id=message_id, quote_text=quote.text, quote_offset=quote.offset
        )

    @staticmethod
    @contextmanager
    def _translate_errors() -> Generator[None]:
        try:
            yield
        except FileReferenceExpired as error:
            raise FileReferenceExpiredError from error
