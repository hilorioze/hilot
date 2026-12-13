from dataclasses import dataclass, replace

from hilot.domain.value_objects.message import AccountId


@dataclass(frozen=True, slots=True, kw_only=True)
class Route:
    task_name: str

    subject: str
    durable: str


DOWNLOAD_ROUTE: Route = Route(
    task_name="download_media", subject="hilot.download", durable="download"
)
TRANSCODE_ROUTE: Route = Route(
    task_name="transcode_media", subject="hilot.transcode", durable="transcode"
)
WATERMARK_ROUTE: Route = Route(
    task_name="check_watermark", subject="hilot.watermark", durable="watermark"
)
TRANSCRIPTION_ROUTE: Route = Route(
    task_name="transcribe_speech", subject="hilot.transcription", durable="transcription"
)

# a task without disk space is retried by the workers of its own queue
DOWNLOAD_RETRY_ROUTE: Route = replace(DOWNLOAD_ROUTE, task_name="retry_download")
TRANSCODE_RETRY_ROUTE: Route = replace(TRANSCODE_ROUTE, task_name="retry_transcode")


def get_delivery_route(account_id: AccountId) -> Route:
    return Route(
        task_name="deliver_media",
        # only the bot process holding the account's session can deliver to it
        subject=f"hilot.delivery.{account_id}",
        durable=f"delivery-{account_id}",
    )


def get_watermark_reply_route(account_id: AccountId) -> Route:
    # only the account can edit its command, so the reply goes through its delivery
    return replace(get_delivery_route(account_id), task_name="reply_watermark_check")


def get_transcription_reply_route(account_id: AccountId) -> Route:
    # only the account can edit its message, so the reply goes through its delivery
    return replace(get_delivery_route(account_id), task_name="reply_transcription")


def get_download_postponement_route(account_id: AccountId) -> Route:
    # only the account can show that its request waits or find it called off, so the postponement goes through its delivery
    return replace(get_delivery_route(account_id), task_name="postpone_download")


def get_transcode_postponement_route(account_id: AccountId) -> Route:
    # only the account can show that its request waits or find it called off, so the postponement goes through its delivery
    return replace(get_delivery_route(account_id), task_name="postpone_transcode")
