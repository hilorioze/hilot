from dataclasses import dataclass
from datetime import datetime

from hilot.domain.value_objects.message import AccountId


# an account whose bot is running, which handles its own messages
@dataclass(frozen=True, slots=True, kw_only=True)
class RunningAccount:
    account_id: AccountId

    # a bot down that long no longer catches up on the messages it missed
    expires_at: datetime
