from datetime import datetime
from typing import Protocol

from hilot.domain.entities.running_account import RunningAccount
from hilot.domain.value_objects.message import AccountId


class RunningAccountRepository(Protocol):
    async def is_running(self, *, account_id: AccountId, now: datetime) -> bool: ...

    async def save(self, running_account: RunningAccount) -> None: ...

    async def delete_expired(self, now: datetime) -> None: ...
