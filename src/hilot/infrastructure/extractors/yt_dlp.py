import asyncio
import logging
import threading
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager, contextmanager
from http import HTTPStatus
from pathlib import Path
from typing import Any, cast, override

from yt_dlp.extractor import gen_extractor_classes
from yt_dlp.extractor.common import InfoExtractor
from yt_dlp.extractor.instagram import InstagramStoryIE as BaseInstagramStoryIE
from yt_dlp.extractor.youtube import YoutubeIE as BaseYoutubeIE
from yt_dlp.networking.exceptions import HTTPError
from yt_dlp.utils import DownloadCancelled, DownloadError, ExtractorError, UnsupportedError
from yt_dlp.utils import GeoRestrictedError as YtDlpGeoRestrictedError
from yt_dlp.YoutubeDL import YoutubeDL

from hilot.domain.errors.extraction import (
    GeoRestrictedError,
    LoginRequiredError,
    MediaUnavailableError,
    NoMediaError,
    TooBigError,
    UnsupportedLinkError,
)
from hilot.domain.interfaces.adapters.disk_space import SpaceReservation
from hilot.domain.interfaces.adapters.link_matcher import LinkMatcher
from hilot.domain.interfaces.adapters.media_extractor import Extraction, MediaExtractor
from hilot.domain.value_objects.cookie import Cookie
from hilot.domain.value_objects.media import ExtractedMedia, MediaKey, PostDetails
from hilot.infrastructure.metrics import EXTRACTIONS, LOGIN_REQUIRED, MEDIA_UNAVAILABLE

from .cookies import fill_cookie_jar, read_cookie_jar

# `noplaylist` only chooses a video over its playlist; without a video id it takes the whole feed
# multi-file posts also come back as playlists, so exclude the feed extractors before they run
_FEEDS: set[str] = {
    "BilibiliSpaceAudio",
    "BilibiliSpaceVideo",
    "GronkhFeed",
    "GronkhVods",
    "KickClips",
    "NicovideoSearchDate",
    "PatreonCampaign",
    "RutubePerson",
    "SoundcloudRelated",
    "SoundcloudSet",
    "SoundcloudTrackStation",
    "SoundcloudUserPermalink",
    "TikTokEffect",
    "TikTokSound",
    "TwitchVideosClips",
    "TwitchVideosCollections",
    "VimeoGroups",
    "YandexMusicArtistAlbums",
    "YandexMusicArtistTracks",
    "YoutubeFavourites",
    "YoutubeLivestreamEmbed",
    "YoutubeNotifications",
    "YoutubeRecommended",
    "YoutubeShortsAudioPivot",
    "YoutubeTab",
}
_FEED_SUFFIXES: tuple[str, ...] = (
    "Artist",
    "Channel",
    "Collection",
    "History",
    "Likes",
    "List",
    "Playlist",
    "Profile",
    "Search",
    "SearchURL",
    "Subscriptions",
    "Tag",
    "TagURL",
    "Tags",
    "User",
    "Videos",
    "WatchLater",
    "Watchlater",
)


def _is_allowed(extractor: type[InfoExtractor]) -> bool:
    # the generic extractor takes any page, and the disabled ones only hand over to it
    if not extractor._ENABLED or extractor.IE_NAME == "generic":  # noqa: SLF001  # pyright: ignore[reportAttributeAccessIssue]
        return False

    # youtube redirects every link of a guest from the eu to its consent page, those of channels too
    if extractor.IE_NAME == "youtube:consent":
        return False

    # a tv channel can be a single live stream
    if extractor._RETURN_TYPE == "video":  # noqa: SLF001
        return True

    key: str = extractor.ie_key()

    return key not in _FEEDS and not key.endswith(_FEED_SUFFIXES)


# yt-dlp takes the extractor key from the class name, including for links inside a post
class YoutubeIE(BaseYoutubeIE):
    @classmethod
    @override
    def suitable(cls, url: str) -> bool:
        # `list` would hand even a single video to `YoutubeTab`
        return cls.get_temp_id(url) is not None


class InstagramStoryIE(BaseInstagramStoryIE):
    @classmethod
    @override
    def suitable(cls, url: str) -> bool:
        # without an id the same extractor returns all stories of the author
        return cls.get_temp_id(url) is not None


_OVERRIDES: dict[str, type[InfoExtractor]] = {
    # typeshed ships a stub for `InfoExtractor` but not for these subclasses
    extractor.ie_key(): cast(type[InfoExtractor], extractor)
    for extractor in (InstagramStoryIE, YoutubeIE)
}
_EXTRACTORS: list[type[InfoExtractor]] = [
    _OVERRIDES.get(extractor.ie_key(), extractor)
    for extractor in gen_extractor_classes()
    if _is_allowed(extractor)
]


class YtDlpLinkMatcher(LinkMatcher):
    @override
    def matches(self, url: str) -> bool:
        return _find_extractor(url) is not None


class YtDlpMediaExtractor(MediaExtractor):
    def __init__(self, *, proxy: str | None, video_required: bool) -> None:
        self._proxy: str | None = proxy
        self._video_required: bool = video_required

    @override
    @asynccontextmanager
    async def extract(
        self, *, url: str, cookies: list[Cookie], directory: Path, size_limit: int
    ) -> AsyncGenerator[_YtDlpExtraction]:
        found: type[InfoExtractor] | None = _find_extractor(url)

        if found is None:
            raise UnsupportedLinkError

        extractor_name: str = found.ie_key()
        EXTRACTIONS.labels(extractor=extractor_name).inc()

        with YoutubeDL(
            {
                # yt-dlp calls only `debug`, `warning` and `error` of its logger, the stubs want a whole class of its own
                "logger": cast(Any, logging.getLogger("yt_dlp")),
                "noprogress": True,
                "proxy": self._proxy,
                "noplaylist": True,
                # the best formats under the limit, or the best ones to report them as too big
                "format": f"(bv*+ba/b)[filesize<?{size_limit}][filesize_approx<?{size_limit}]/bv*+ba/b",
                # what telegram plays without transcoding
                "format_sort": ["vcodec:h264", "acodec:aac", "ext:mp4:m4a"],
                "paths": {"home": str(directory)},
                # a long description as the title would overflow the file name limit of 255 bytes
                "outtmpl": "%(title).150B [%(id)s].%(ext)s",
            },
            auto_init=False,
        ) as ydl:
            for extractor in _EXTRACTORS:
                # yt-dlp instantiates classes by key from its own registry, losing the overrides
                if extractor.ie_key() in _OVERRIDES:
                    ydl.add_info_extractor(extractor())
                else:
                    # the stubs take only instances, yt-dlp loads the classes on demand
                    ydl.add_info_extractor(extractor)  # pyright: ignore[reportArgumentType]

            fill_cookie_jar(jar=ydl.cookiejar, cookies=cookies)

            with _translate_errors(extractor_name):
                # the stubs type the info without the fields yt-dlp adds to it
                info: dict[str, Any] | None = cast(
                    dict[str, Any] | None,
                    await asyncio.to_thread(ydl.extract_info, url, download=False),
                )

            # an extractor returns nothing for a link without its media, like a telegram post with only photos
            if info is None:
                raise NoMediaError

            infos: list[dict[str, Any]] = self._list_infos(info)

            # yt-dlp gets a tiktok photo post only as its track, so an extraction without a video can be left to another extractor
            # a format of an unknown codec, like facebook's progressive ones, has no `vcodec` at all
            if self._video_required and all(info.get("vcodec") == "none" for info in infos):
                raise NoMediaError

            yield _YtDlpExtraction(
                ydl=ydl, infos=infos, size_limit=size_limit, extractor_name=extractor_name
            )

    @classmethod
    def _list_infos(cls, info: dict[str, Any]) -> list[dict[str, Any]]:
        if info.get("_type") != "playlist":
            return [info]

        # a playlist lists the videos or other playlists
        return [video for entry in info["entries"] for video in cls._list_infos(entry)]


class _YtDlpExtraction(Extraction):
    def __init__(
        self, *, ydl: YoutubeDL, infos: list[dict[str, Any]], size_limit: int, extractor_name: str
    ) -> None:
        self._ydl: YoutubeDL = ydl
        self._infos: dict[ExtractedMedia, dict[str, Any]] = {
            self._create_entry(info): info for info in infos
        }
        self._size_limit: int = size_limit
        self._extractor_name: str = extractor_name
        self._cancelled: threading.Event = threading.Event()
        # yt-dlp takes one progress hook for the whole extraction, whose entries download one at a time
        self._reservation: SpaceReservation | None = None
        # yt-dlp downloads the formats of a merged video apart, fragmented ones at once from their threads
        self._written: dict[str, int] = {}
        self._written_lock: threading.Lock = threading.Lock()

        ydl.add_progress_hook(self._check_progress)
        ydl.add_postprocessor_hook(self._check_processing)

    @property
    @override
    def entries(self) -> list[ExtractedMedia]:
        return list(self._infos)

    @property
    @override
    def cookies(self) -> list[Cookie]:
        return read_cookie_jar(self._ydl.cookiejar)

    @override
    @asynccontextmanager
    async def download(
        self, *, entry: ExtractedMedia, reservation: SpaceReservation
    ) -> AsyncGenerator[Path]:
        self._reservation = reservation
        self._written = {}

        try:
            with _translate_errors(self._extractor_name):
                info: dict[str, Any] = cast(
                    dict[str, Any],
                    await asyncio.to_thread(
                        # the info keeps the formats, so yt-dlp selects them again and downloads them
                        self._ydl.process_ie_result,
                        self._infos[entry],  # pyright: ignore[reportArgumentType]
                        download=True,
                    ),
                )
        except asyncio.CancelledError:
            # a thread can't be cancelled, so the progress hook stops the download
            self._cancelled.set()
            raise

        path: Path = Path(info["requested_downloads"][0]["filepath"])

        try:
            yield path
        finally:
            await asyncio.to_thread(path.unlink)

    def _check_progress(self, progress: dict[str, Any]) -> None:
        if self._cancelled.is_set():
            raise DownloadCancelled

        with self._written_lock:
            self._written[progress["filename"]] = progress.get("downloaded_bytes", 0)
            written: int = sum(self._written.values())

        # the size of a format is often unknown or only estimated beforehand
        if written > self._size_limit:
            raise TooBigError(size=None)

        # yt-dlp reports only during a download, which sets its reservation first
        cast(SpaceReservation, self._reservation).check(written)

    # a postprocessor, like the merger of the formats or a fixup, writes the whole file anew before it deletes the downloaded ones
    def _check_processing(self, progress: dict[str, Any]) -> None:
        # the last one only moves the files into place
        if progress["postprocessor"] == "MoveFiles":
            return

        written: int = sum(self._written.values())

        if progress["status"] == "started":
            cast(SpaceReservation, self._reservation).resize(2 * written)
        elif progress["status"] == "finished":
            cast(SpaceReservation, self._reservation).resize(written)

    @staticmethod
    def _create_entry(info: dict[str, Any]) -> ExtractedMedia:
        return ExtractedMedia(
            media_key=MediaKey(extractor=info["extractor_key"], media_id=info["id"]),
            # the info of a merged format has only an estimated size
            size=info.get("filesize") or info.get("filesize_approx"),
            title=info.get("track") or info.get("title"),
            performer=info.get("artist") or info.get("uploader"),
            post=PostDetails(
                url=info["webpage_url"],
                title=info.get("title"),
                description=info.get("description") or None,
                author=info.get("channel") or info.get("uploader"),
                # both lead to the author, youtube's uploader page by the handle and the channel one by the id
                author_url=info.get("uploader_url") or info.get("channel_url"),
            ),
        )


# yt-dlp takes a link with the first extractor suitable for it
def _find_extractor(url: str) -> type[InfoExtractor] | None:
    return next((extractor for extractor in _EXTRACTORS if extractor.suitable(url)), None)


@contextmanager
def _translate_errors(extractor_name: str) -> Generator[None]:
    try:
        yield
    except DownloadError as error:
        # yt-dlp reports its errors as a `DownloadError` with the original error inside
        raise _translate_error(error=error.exc_info[1], extractor_name=extractor_name) from error


def _translate_error(*, error: BaseException | None, extractor_name: str) -> Exception:
    match error:
        # a short link to a page no extractor takes gives a `DownloadError` without an exception
        case None | UnsupportedError():
            return UnsupportedLinkError()
        case YtDlpGeoRestrictedError():
            return GeoRestrictedError()
        # yt-dlp has no own errors for a missing login or media, only their messages
        case ExtractorError() if error.orig_msg.startswith("No video formats found"):
            return NoMediaError()
        case ExtractorError() if "--cookies" in error.orig_msg or _is_unauthorized(error):
            LOGIN_REQUIRED.labels(extractor=extractor_name).inc()

            return LoginRequiredError()
        case _:
            MEDIA_UNAVAILABLE.labels(extractor=extractor_name).inc()

            return MediaUnavailableError()


# a site refusing the cookies of a login gives only its 401, without the hint a guest gets
def _is_unauthorized(error: ExtractorError) -> bool:
    return isinstance(error.cause, HTTPError) and error.cause.status == HTTPStatus.UNAUTHORIZED
