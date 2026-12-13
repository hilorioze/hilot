import asyncio

from dishka import AsyncContainer, Provider, Scope, make_async_container, provide_all

from hilot.application.media.report_failure import ReportFailure
from hilot.application.media.transcode import TranscodeMedia
from hilot.infrastructure.queue.routes import TRANSCODE_RETRY_ROUTE, TRANSCODE_ROUTE, Route
from hilot.presentation.taskiq.media import retry_transcode, transcode_media

from .config.database import DatabaseConfig
from .config.disk import DiskConfig
from .config.loader import load_config
from .config.nats import NATSConfig
from .config.s3 import S3Config
from .config.schemas import TranscoderSchema
from .config.stored_file import StoredFileConfig
from .di.database import DatabaseProvider
from .di.media import DiskSpaceProvider, FfmpegProvider, WorkspaceProvider
from .di.queue import QueueProvider
from .di.s3 import S3Provider
from .di.stored_file import StoredFileProvider
from .worker import configure_logging, create_shutdown_event, run_worker


class _InteractorProvider(Provider):
    scope = Scope.REQUEST

    interactors = provide_all(TranscodeMedia, ReportFailure)


async def run() -> None:
    schema: TranscoderSchema = load_config(schema=TranscoderSchema, secrets_scope="transcoder")

    container: AsyncContainer = make_async_container(
        DatabaseProvider(),
        S3Provider(),
        StoredFileProvider(),
        QueueProvider(),
        WorkspaceProvider(),
        DiskSpaceProvider(),
        FfmpegProvider(),
        _InteractorProvider(),
        context={
            DatabaseConfig: schema.database,
            S3Config: schema.s3,
            StoredFileConfig: schema.stored_file,
            NATSConfig: schema.nats,
            Route: TRANSCODE_ROUTE,
            DiskConfig: schema.disk,
        },
    )

    await run_worker(
        container=container,
        config=schema.transcoder,
        tasks={TRANSCODE_ROUTE: transcode_media, TRANSCODE_RETRY_ROUTE: retry_transcode},
        shutdown=create_shutdown_event(),
    )

    await container.close()


def main() -> None:
    configure_logging()

    asyncio.run(run())


if __name__ == "__main__":
    main()
