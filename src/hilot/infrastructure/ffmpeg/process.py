import asyncio
import subprocess
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path


@asynccontextmanager
async def open_process(*args: str | Path) -> AsyncGenerator[asyncio.subprocess.Process]:
    process: asyncio.subprocess.Process = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE
    )

    try:
        yield process
    finally:
        # a cancelled task or a failed reader would leave the process running
        if process.returncode is None:
            process.kill()
            await process.wait()


async def run_process(*args: str | Path) -> bytes:
    async with open_process(*args) as process:
        stdout: bytes = (await process.communicate())[0]

    if process.returncode:
        raise subprocess.CalledProcessError(returncode=process.returncode, cmd=args, output=stdout)

    return stdout
