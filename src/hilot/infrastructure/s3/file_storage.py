import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import override

from types_aiobotocore_s3.client import S3Client
from types_aiobotocore_s3.paginator import ListObjectsV2Paginator
from types_aiobotocore_s3.type_defs import GetObjectOutputTypeDef, ObjectIdentifierTypeDef

from hilot.domain.errors.file_storage import StoredFileGoneError
from hilot.domain.interfaces.adapters.file_storage import FileStorage, FileStorageExpiry
from hilot.domain.value_objects.media import StorageKey


class S3FileStorage(FileStorage):
    def __init__(self, *, client: S3Client, bucket: str) -> None:
        self._client: S3Client = client
        self._bucket: str = bucket

    @override
    async def upload(self, path: Path) -> StorageKey:
        key: StorageKey = StorageKey(str(uuid.uuid7()))

        with path.open("rb") as file:
            await self._client.put_object(Bucket=self._bucket, Key=key, Body=file)

        return key

    @override
    async def download(self, *, key: StorageKey, path: Path) -> None:
        try:
            response: GetObjectOutputTypeDef = await self._client.get_object(
                Bucket=self._bucket, Key=key
            )
        except self._client.exceptions.NoSuchKey as error:
            raise StoredFileGoneError from error

        with path.open("wb") as file:
            async for chunk in response["Body"].iter_chunks():
                file.write(chunk)

    @override
    async def delete(self, key: StorageKey) -> None:
        await self._client.delete_object(Bucket=self._bucket, Key=key)


class S3FileStorageExpiry(FileStorageExpiry):
    def __init__(self, *, client: S3Client, bucket: str, lifetime: timedelta) -> None:
        self._client: S3Client = client
        self._bucket: str = bucket
        self._lifetime: timedelta = lifetime

    @override
    async def delete_expired(self, now: datetime) -> None:
        uploaded_before: datetime = now - self._lifetime
        paginator: ListObjectsV2Paginator = self._client.get_paginator("list_objects_v2")

        # a page lists up to 1000 objects, as many as one request deletes
        async for page in paginator.paginate(Bucket=self._bucket):
            # s3 lists every object with its key and upload time; the stubs mark every response field optional
            keys: list[ObjectIdentifierTypeDef] = [
                {"Key": item["Key"]}  # pyright: ignore[reportTypedDictNotRequiredAccess]
                for item in page.get("Contents", [])
                if item["LastModified"] <= uploaded_before  # pyright: ignore[reportTypedDictNotRequiredAccess]
            ]

            # s3 refuses a delete of no objects
            if keys:
                await self._client.delete_objects(
                    Bucket=self._bucket, Delete={"Objects": keys, "Quiet": True}
                )
