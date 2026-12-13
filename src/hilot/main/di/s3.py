from collections.abc import AsyncGenerator

from dishka import Provider, Scope, from_context, provide
from types_aiobotocore_s3.client import S3Client

from hilot.domain.interfaces.adapters.file_storage import FileStorage, FileStorageExpiry
from hilot.infrastructure.s3.client import create_s3_client
from hilot.infrastructure.s3.file_storage import S3FileStorage, S3FileStorageExpiry
from hilot.main.config.s3 import S3Config
from hilot.main.config.stored_file import StoredFileConfig


class S3Provider(Provider):
    config = from_context(provides=S3Config, scope=Scope.APP)

    @provide(scope=Scope.APP)
    async def get_client(self, config: S3Config) -> AsyncGenerator[S3Client]:
        async with create_s3_client(
            endpoint_url=config.endpoint_url,
            region=config.region,
            access_key_id=config.access_key_id,
            secret_access_key=config.secret_access_key.get_secret_value(),
        ) as client:
            yield client

    @provide(scope=Scope.APP)
    def get_file_storage(self, *, client: S3Client, config: S3Config) -> FileStorage:
        return S3FileStorage(client=client, bucket=config.bucket)


class FileStorageExpiryProvider(Provider):
    @provide(scope=Scope.APP)
    def get_file_storage_expiry(
        self, *, client: S3Client, s3_config: S3Config, stored_file_config: StoredFileConfig
    ) -> FileStorageExpiry:
        return S3FileStorageExpiry(
            client=client, bucket=s3_config.bucket, lifetime=stored_file_config.lifetime
        )
