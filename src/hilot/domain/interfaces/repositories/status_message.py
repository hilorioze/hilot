from datetime import datetime
from typing import Protocol

from hilot.domain.entities.status_message import StatusMessage
from hilot.domain.value_objects.message import SourceMessage


class StatusMessageRepository(Protocol):
    async def get(self, source: SourceMessage) -> StatusMessage | None: ...

    async def add(self, status_message: StatusMessage) -> None: ...

    async def delete(self, status_message: StatusMessage) -> None: ...

    async def delete_expired(self, now: datetime) -> None: ...
