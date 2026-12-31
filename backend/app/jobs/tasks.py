"""Single-instance NAS jobs. Historical downloads never overwrite live observations."""

import asyncio
import logging
import math
from datetime import datetime

import httpx

from app.jobs.history import history_step as history_step
from app.providers.eastmoney import CN_TZ
from app.services.research import HOOK, process, settle
from app.storage.database import connection

log = logging.getLogger(__name__)

logging.getLogger("httpx").setLevel(logging.WARNING)


def update_calendar():
    import akshare as ak

    days = [(str(d),) for d in ak.tool_trade_date_hist_sina()["trade_date"]]
    if len(days) < 1000:
        raise ValueError("日历数据不完整")
    with connection() as c:
        c.executemany("INSERT OR IGNORE INTO sessions VALUES(?)", days)


def update_index(now):
    import akshare as ak

    frame = ak.stock_zh_index_daily(symbol="sh000001").tail(500)
    today = now.date().isoformat()
    rows = [
        (str(r.date), float(r.open), float(r.close))
        for r in frame.itertuples()
        if (str(r.date) < today or (str(r.date) == today and now.hour >= 16))
        and all(math.isfinite(x) and x > 0 for x in (r.open, r.close))
    ]
    if not rows:
        raise ValueError("无上证指数收盘数据")
    with connection() as c:
        c.executemany("INSERT OR REPLACE INTO benchmark VALUES(?,?,?)", rows)


async def maintenance():
    last = index_slot = None
    while True:
        try:
            today = datetime.now(CN_TZ).date().isoformat()
            if today != last:
                try:
                    await asyncio.wait_for(asyncio.to_thread(update_calendar), 30)
                except Exception:
                    log.warning("交易日历同步失败，使用本地缓存")
                with connection() as c:
                    settle(c, today)
                last = today
            now = datetime.now(CN_TZ)
            slot = (today, now.hour >= 16)
            if slot != index_slot:
                try:
                    await asyncio.wait_for(asyncio.to_thread(update_index, now), 30)
                except Exception:
                    log.warning("上证指数同步失败，仅使用已缓存的日期")
                index_slot = slot
            await asyncio.sleep(30)
        except Exception:
            log.exception("日历和指数同步稍后重试")
            await asyncio.sleep(30)


async def notify(day, m):
    if not HOOK.startswith("https://"):
        return
    now = datetime.now(CN_TZ)
    if day != now.date().isoformat() or not 0 <= now.hour * 60 + now.minute - m <= 2:
        return
    with connection() as c:
        rows = c.execute(
            """SELECT p.* FROM pulse_log p JOIN favorites USING(code)
           LEFT JOIN alerts a ON a.day=p.day AND a.code=p.code
           WHERE p.day=? AND p.m=? AND (a.m IS NULL OR p.m-a.m>=15)
           ORDER BY p.score DESC""",
            (day, m),
        ).fetchall()
    picks = {}
    for r in rows:
        picks.setdefault(r["code"], r)
    if not picks:
        return
    lines = [f"{day} {m // 60:02}:{m % 60:02} 自选异动"]
    for r in list(picks.values())[:20]:
        lines.append(f"{r['name']} {r['code']} · {r['w']}分钟 {r['multiple']}倍 · {r['move']:+.2f}个百分点")
    ok = False
    try:
        async with httpx.AsyncClient(timeout=5, follow_redirects=False) as client:
            response = await client.post(
                HOOK, json={"msgtype": "text", "text": {"content": "\n".join(lines)}}
            )
            ok = response.is_success and response.json().get("errcode") == 0
    except Exception:
        log.warning("自选推送未送达")
    with connection() as c:
        c.executemany(
            "INSERT OR REPLACE INTO alerts VALUES(?,?,?,?)",
            [(day, code, m, "接口已接受" if ok else "失败") for code in list(picks)[:20]],
        )


async def analyze(t):
    day = t.date().isoformat()
    m = t.hour * 60 + t.minute
    try:
        await asyncio.to_thread(process, day, m)
        await notify(day, m)
    except Exception:
        log.exception("研究模块异常，行情快照已单独保存")
