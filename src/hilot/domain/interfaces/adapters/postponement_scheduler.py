from typing import Protocol

from hilot.domain.value_objects.download import DownloadRequest, DownloadResult


class PostponementScheduler(Protocol):
    async def schedule_download_postponement(self, request: DownloadRequest) -> None: ...

    async def schedule_transcode_postponement(self, result: DownloadResult) -> None: ...


# a retry comes after a while, as the other tasks free the disk
class RetryScheduler(Protocol):
    async def schedule_download_retry(self, request: DownloadRequest) -> None: ...

    async def schedule_transcode_retry(self, result: DownloadResult) -> None: ...
