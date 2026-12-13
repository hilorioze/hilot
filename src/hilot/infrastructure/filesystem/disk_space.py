import shutil
import tempfile
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import override

from hilot.domain.errors.disk_space import NotEnoughSpaceError
from hilot.domain.interfaces.adapters.disk_space import DiskSpace, SpaceReservation


class LocalDiskSpace(DiskSpace):
    def __init__(self, *, min_free_space: int) -> None:
        self._min_free_space: int = min_free_space
        self._reservations: list[_LocalSpaceReservation] = []

    @override
    @asynccontextmanager
    async def reserve(self, size: int | None) -> AsyncGenerator[_LocalSpaceReservation]:
        reservation: _LocalSpaceReservation = _LocalSpaceReservation(
            disk_space=self, size=size or 0
        )
        self._reservations.append(reservation)

        try:
            self.ensure_free_space()

            yield reservation
        finally:
            self._reservations.remove(reservation)

    def ensure_free_space(self) -> None:
        # the workspaces live in the temporary directory
        # btrfs counts a write in the used space only at its next commit, so there the free space runs up to ~30s of writes ahead
        free_space: int = shutil.disk_usage(tempfile.gettempdir()).free - sum(
            reservation.pending for reservation in self._reservations
        )

        if free_space < self._min_free_space:
            raise NotEnoughSpaceError


class _LocalSpaceReservation(SpaceReservation):
    def __init__(self, *, disk_space: LocalDiskSpace, size: int) -> None:
        self._disk_space: LocalDiskSpace = disk_space
        self._size: int = size
        self._written: int = 0

    # the written part of a file already takes its space out of the free space
    @property
    def pending(self) -> int:
        return max(self._size - self._written, 0)

    @override
    def check(self, written: int) -> None:
        self._written = written

        # a file within its size takes the space checked as it was reserved
        if written > self._size:
            self._disk_space.ensure_free_space()

    @override
    def resize(self, size: int) -> None:
        self._size = size

        self._disk_space.ensure_free_space()
