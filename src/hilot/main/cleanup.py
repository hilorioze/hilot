import asyncio

from dishka import AsyncContainer, Provider, Scope, make_async_container, provide_all

from hilot.application.cleanup.delete_expired import DeleteExpiredData

from .config.database import DatabaseConfig
from .config.loader import load_config
from .config.s3 import S3Config
from .config.schemas import CleanupSchema
from .config.stored_file import StoredFileConfig
from .di.database import DatabaseProvider
from .di.s3 import FileStorageExpiryProvider, S3Provider
from .di.stored_file import StoredFileProvider
from .di.transcriptions import CachedTranscriptExpiryProvider
from .di.watermarks import CachedWatermarkCheckProvider


class _InteractorProvider(Provider):
    scope = Scope.REQUEST

    interactors = provide_all(DeleteExpiredData)


async def run() -> None:
    schema: CleanupSchema = load_config(schema=CleanupSchema, secrets_scope="cleanup")

    container: AsyncContainer = make_async_container(
        DatabaseProvider(),
        S3Provider(),
        StoredFileProvider(),
        FileStorageExpiryProvider(),
        CachedWatermarkCheckProvider(),
        CachedTranscriptExpiryProvider(),
        _InteractorProvider(),
        context={
            DatabaseConfig: schema.database,
            S3Config: schema.s3,
            StoredFileConfig: schema.stored_file,
        },
    )

    async with container() as request_container:
        interactor: DeleteExpiredData = await request_container.get(DeleteExpiredData)

        await interactor()

    await container.close()


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
