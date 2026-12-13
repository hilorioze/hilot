import asyncio
from datetime import timedelta

from dishka import AsyncContainer

from hilot.application.accounts.running import MarkAccountRunning, MarkAccountRunningDTO

# far shorter than the catch-up period, so a running bot never looks gone
_INTERVAL: timedelta = timedelta(minutes=1)


async def mark_running(*, container: AsyncContainer, catch_up_period: timedelta) -> None:
    while True:
        async with container() as request_container:
            interactor: MarkAccountRunning = await request_container.get(MarkAccountRunning)
            await interactor(MarkAccountRunningDTO(catch_up_period=catch_up_period))

        await asyncio.sleep(_INTERVAL.total_seconds())
