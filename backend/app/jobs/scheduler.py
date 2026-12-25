import asyncio
import logging
from datetime import datetime

from app.models.learning import VERSION
from app.providers.eastmoney import CN_TZ
from app.services.model_lab import start
from app.storage.database import connection

log = logging.getLogger(__name__)


async def schedule():
    """Retry the hourly slot until the calendar and today's close are available."""
    last = None
    while True:
        try:
            now = datetime.now(CN_TZ)
            today = now.date().isoformat()
            slot = (today, now.hour)
            if now.hour >= 16 and slot != last:
                with connection() as c:
                    ready = c.execute("SELECT 1 FROM sessions WHERE day=?", (today,)).fetchone()
                    saved = c.execute(
                        "SELECT 1 FROM lab_runs WHERE day=? AND version=?", (today, VERSION)
                    ).fetchone()
                if ready and not saved and start():
                    last = slot
        except Exception:
            log.exception("模型调度异常")
        await asyncio.sleep(60)
