import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any, NewType

from adaptix import Retort
from dishka.integrations.taskiq import FromDishka, inject

from hilot.application.media.deliver import DeliverMedia, DeliverMediaDTO
from hilot.application.media.download import DownloadMedia, DownloadMediaDTO
from hilot.application.media.postpone import PostponeMedia, PostponeMediaDTO
from hilot.application.media.report_failure import ReportFailure, ReportFailureDTO
from hilot.application.media.transcode import TranscodeMedia, TranscodeMediaDTO
from hilot.domain.value_objects.download import DownloadRequest, DownloadResult

PostponeDelay = NewType("PostponeDelay", timedelta)


@asynccontextmanager
async def _report_failure(
    *, interactor: ReportFailure, request: DownloadRequest
) -> AsyncGenerator[None]:
    try:
        yield
    # a bug of hilot or of a library still gets the sender a reply, and the task still fails for the alert
    except Exception:
        await interactor(ReportFailureDTO(request=request))

        raise


async def _download(
    *,
    payload: dict[str, Any],
    retort: Retort,
    interactor: DownloadMedia,
    failure_reporter: ReportFailure,
) -> None:
    request: DownloadRequest = retort.load(payload, DownloadRequest)

    async with _report_failure(interactor=failure_reporter, request=request):
        await interactor(DownloadMediaDTO(request=request))


async def _transcode(
    *,
    payload: dict[str, Any],
    retort: Retort,
    interactor: TranscodeMedia,
    failure_reporter: ReportFailure,
) -> None:
    result: DownloadResult = retort.load(payload, DownloadResult)

    async with _report_failure(interactor=failure_reporter, request=result.request):
        await interactor(TranscodeMediaDTO(result=result))


@inject(patch_module=True)
async def download_media(
    *,
    payload: dict[str, Any],
    retort: FromDishka[Retort],
    interactor: FromDishka[DownloadMedia],
    failure_reporter: FromDishka[ReportFailure],
) -> None:
    await _download(
        payload=payload, retort=retort, interactor=interactor, failure_reporter=failure_reporter
    )


@inject(patch_module=True)
async def retry_download(
    *,
    payload: dict[str, Any],
    retort: FromDishka[Retort],
    interactor: FromDishka[DownloadMedia],
    failure_reporter: FromDishka[ReportFailure],
    postpone_delay: FromDishka[PostponeDelay],
) -> None:
    await asyncio.sleep(postpone_delay.total_seconds())

    await _download(
        payload=payload, retort=retort, interactor=interactor, failure_reporter=failure_reporter
    )


@inject(patch_module=True)
async def transcode_media(
    *,
    payload: dict[str, Any],
    retort: FromDishka[Retort],
    interactor: FromDishka[TranscodeMedia],
    failure_reporter: FromDishka[ReportFailure],
) -> None:
    await _transcode(
        payload=payload, retort=retort, interactor=interactor, failure_reporter=failure_reporter
    )


@inject(patch_module=True)
async def retry_transcode(
    *,
    payload: dict[str, Any],
    retort: FromDishka[Retort],
    interactor: FromDishka[TranscodeMedia],
    failure_reporter: FromDishka[ReportFailure],
    postpone_delay: FromDishka[PostponeDelay],
) -> None:
    await asyncio.sleep(postpone_delay.total_seconds())

    await _transcode(
        payload=payload, retort=retort, interactor=interactor, failure_reporter=failure_reporter
    )


@inject(patch_module=True)
async def postpone_download(
    *,
    payload: dict[str, Any],
    retort: FromDishka[Retort],
    interactor: FromDishka[PostponeMedia],
    failure_reporter: FromDishka[ReportFailure],
) -> None:
    request: DownloadRequest = retort.load(payload, DownloadRequest)

    async with _report_failure(interactor=failure_reporter, request=request):
        await interactor(PostponeMediaDTO(request=request, result=None))


@inject(patch_module=True)
async def postpone_transcode(
    *,
    payload: dict[str, Any],
    retort: FromDishka[Retort],
    interactor: FromDishka[PostponeMedia],
    failure_reporter: FromDishka[ReportFailure],
) -> None:
    result: DownloadResult = retort.load(payload, DownloadResult)

    async with _report_failure(interactor=failure_reporter, request=result.request):
        await interactor(PostponeMediaDTO(request=result.request, result=result))


@inject(patch_module=True)
async def deliver_media(
    *,
    payload: dict[str, Any],
    retort: FromDishka[Retort],
    interactor: FromDishka[DeliverMedia],
) -> None:
    await interactor(DeliverMediaDTO(result=retort.load(payload, DownloadResult)))
