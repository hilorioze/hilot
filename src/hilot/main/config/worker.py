from dataclasses import dataclass, field
from datetime import timedelta

from dature.fields.secret_str import SecretStr

from hilot.domain.value_objects.cookie import DEFAULT_COOKIE_STORE

from .check_in import CheckInConfig
from .http import HTTPConfig


@dataclass(frozen=True, slots=True, kw_only=True)
class WorkerConfig:
    concurrency: int

    http: HTTPConfig


@dataclass(frozen=True, slots=True, kw_only=True)
class BotConfig(WorkerConfig):
    max_message_age: timedelta

    check_ins: list[CheckInConfig] = field(default_factory=list)


@dataclass(frozen=True, slots=True, kw_only=True)
class DownloaderConfig(WorkerConfig):
    proxy: SecretStr | None = None
    # in the order a download tries them
    cookie_stores: list[str] = field(default_factory=lambda: [DEFAULT_COOKIE_STORE])


@dataclass(frozen=True, slots=True, kw_only=True)
class DetectorConfig(WorkerConfig):
    # the devtools address of the browser the attestations and the accounts come from
    browser_url: str
