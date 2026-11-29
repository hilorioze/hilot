from typing import Protocol

from hilot.domain.value_objects.cookie import Cookie, CookieStore


class CookieRepository(Protocol):
    async def get_all(self, store: CookieStore) -> list[Cookie]: ...

    async def save(self, *, store: CookieStore, cookies: list[Cookie]) -> None: ...

    async def delete(self, *, store: CookieStore, cookies: list[Cookie]) -> None: ...
