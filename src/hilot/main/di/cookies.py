from dishka import Provider, Scope, from_context, provide

from hilot.domain.interfaces.repositories.cookie import CookieRepository
from hilot.domain.value_objects.cookie import CookieStore
from hilot.infrastructure.database.sql.repositories.cookie import SQLCookieRepository
from hilot.main.config.worker import DownloaderConfig


class CookiesProvider(Provider):
    cookie_repository = provide(
        SQLCookieRepository, provides=CookieRepository, scope=Scope.REQUEST
    )


class CookieStoresProvider(Provider):
    config = from_context(provides=DownloaderConfig, scope=Scope.APP)

    @provide(scope=Scope.APP)
    def get_cookie_stores(self, config: DownloaderConfig) -> list[CookieStore]:
        return [CookieStore(store) for store in config.cookie_stores]
