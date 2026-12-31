"""A single scheduler per NAS API instance. No startup work during imports."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.jobs.history import download_history
from app.jobs.scheduler import schedule
from app.jobs.tasks import maintenance
from app.storage.database import initialize_database

logger = logging.getLogger(__name__)


async def supervise(name: str, job: Callable[[], Awaitable[None]]) -> None:
    while True:
        try:
            await job()
            logger.error("worker stopped name=%s", name)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("worker failed name=%s", name)
        await asyncio.sleep(30)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await asyncio.to_thread(initialize_database)
    jobs = {
        "collector": app.state.collector.run_forever,
        "history": download_history,
        "maintenance": maintenance,
        "models": schedule,
    }
    tasks = (
        [asyncio.create_task(supervise(name, job), name=name) for name, job in jobs.items()]
        if app.state.jobs_enabled
        else []
    )
    app.state.tasks = tasks
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
