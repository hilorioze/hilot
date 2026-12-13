from contextlib import AbstractAsyncContextManager
from typing import Protocol


# a file written past its reserved size takes the space as it grows
class SpaceReservation(Protocol):
    # the downloads report from their threads, so the checks are synchronous
    def check(self, written: int) -> None: ...

    # processing writes a new file next to the old ones, which need their space until it's done
    def resize(self, size: int) -> None: ...


class DiskSpace(Protocol):
    # a file of an unknown size reserves nothing beforehand
    def reserve(self, size: int | None) -> AbstractAsyncContextManager[SpaceReservation]: ...
