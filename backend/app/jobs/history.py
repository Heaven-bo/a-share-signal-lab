"""One durable download attempt at a time. Never hold a transaction across network I/O."""

import asyncio
import logging
import math
import time
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime

import httpx

from app.providers.bao_history import BaoHistory, symbol
from app.providers.eastmoney import CN_TZ
from app.providers.history import EastmoneyHistoryProvider
from app.services.research import settle
from app.storage import history as db
from app.storage.database import connection

log = logging.getLogger(__name__)


def failure(exc):
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        wait = 0
        retry = exc.response.headers.get("Retry-After")
        if retry:
            try:
                wait = (
                    int(retry)
                    if retry.isdigit()
                    else math.ceil(parsedate_to_datetime(retry).timestamp() - time.time())
                )
            except (ValueError, TypeError, OverflowError):
                pass
        if status in (403, 429):
            return ("HTTP 429 请求过频" if status == 429 else "HTTP 403 访问被拒绝"), max(db.COOLDOWN, wait)
        return f"HTTP {status}", max(0, wait)
    if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
        return "请求超时", 0
    if isinstance(exc, (OSError, httpx.TransportError)):
        return "网络连接异常", 0
    if isinstance(exc, (ValueError, KeyError, IndexError, TypeError, AttributeError)):
        return "返回格式异常", 0
    return "采集异常 " + type(exc).__name__, 0


def validate(rows, scope, code, source):
    bars = {}
    halted = set()
    for r in rows:
        try:
            day = date.fromisoformat(r.trade_date).isoformat()
            if getattr(r, "code", code) != code or not scope.start <= day <= scope.end or day in scope.known:
                continue
            if source == "baostock" and r.price is None and r.volume == 0:
                halted.add(day)
                continue
            op, hi, lo, cl, vol, amount = r.open_price, r.high_price, r.low_price, r.price, r.volume, r.amount
            if not all(x and math.isfinite(x) and x > 0 for x in (op, hi, lo, cl, vol, amount)):
                continue
            if not lo <= min(op, cl) <= max(op, cl) <= hi:
                continue
            pct = r.pct_change if r.pct_change is not None and math.isfinite(r.pct_change) else None
            bars[day] = (code, day, op, hi, lo, cl, pct, vol, amount)
        except (ValueError, TypeError, AttributeError):
            continue
    return list(bars.values()), halted - bars.keys()


def finish(today):
    with connection() as c:
        c.execute("BEGIN IMMEDIATE")
        if not db.active(c) or c.execute("SELECT 1 FROM history_queue WHERE state='pending'").fetchone():
            return
        c.execute("UPDATE history_state SET active=0")
        c.execute("UPDATE history_run SET current=NULL,source=NULL")
    with connection() as c:
        settle(c, today.isoformat(), full=True)


def prepare(now, today, backup):
    with connection() as c:
        c.execute("BEGIN IMMEDIATE")
        if not db.active(c):
            return None
        run = c.execute("SELECT * FROM history_run WHERE id=1").fetchone()
        if run["next_at"] > now:
            return None
        job = c.execute(
            """SELECT q.code,q.years,coalesce(d.attempts,0),d.source
            FROM history_queue q LEFT JOIN history_detail d USING(code)
            WHERE q.state='pending' AND coalesce(d.ready,0)<=?
            ORDER BY coalesce(d.ready,0) DESC,q.code LIMIT 1""",
            (now,),
        ).fetchone()
        if not job:
            return (
                None
                if c.execute("SELECT 1 FROM history_queue WHERE state='pending'").fetchone()
                else "finish"
            )
        code, years, attempts, previous = job
        scope = db.coverage(c, code, years, today)
        if scope.complete or (scope.expected == 0 and not scope.missing):
            state = "done" if scope.complete else "partial"
            db.save_result(
                c,
                (code, years),
                now,
                scope,
                state,
                None if scope.complete else "暂无可交易日",
                "local",
                0,
                asof=today.isoformat(),
            )
            return "local"
        available = {
            r["name"]: r
            for r in c.execute("SELECT * FROM history_source WHERE cooldown<=?", (now,))
            if backup or r["name"] == "eastmoney"
        }
        if not available:
            return None
        # Probe a cooled source before returning to normal routing.
        preferred = "baostock" if previous == "eastmoney" else "eastmoney"
        source = min(available, key=lambda n: (not available[n]["cooldown"], n != preferred))
        stock = c.execute(
            """SELECT name,exchange,industry FROM market_observations
            WHERE code=? ORDER BY trade_date DESC LIMIT 1""",
            (code,),
        ).fetchone()
        c.execute("UPDATE history_run SET current=?,source=?", (code, source))
        return (
            code,
            years,
            attempts + 1,
            source,
            tuple(stock) if stock else (code, "SSE" if code.startswith("6") else "SZSE", None),
            scope,
        )


def commit(job, today, now, bars, halted, error, block, backup):
    code, years, attempt, source, _, _ = job
    with connection() as c:
        c.execute("BEGIN IMMEDIATE")
        db.record_source(c, source, now, error, block)
        delay = c.execute("SELECT delay FROM history_source WHERE name=?", (source,)).fetchone()[0]
        c.execute("UPDATE history_run SET next_at=?,current=NULL,source=NULL", (now + math.ceil(delay),))
        if not c.execute(
            "SELECT 1 FROM history_queue WHERE code=? AND years=? AND state='pending'", (code, years)
        ).fetchone():
            return
        c.executemany("INSERT OR REPLACE INTO bars VALUES(?,?,?,?,?,?,?,?,?)", bars)
        c.executemany("INSERT OR IGNORE INTO history_halt VALUES(?,?)", ((code, d) for d in halted))
        scope = db.coverage(c, code, years, today)
        ready = 0
        if scope.complete:
            state, reason = "done", None
        else:
            reason = error or (
                "交易日历不足，覆盖待核验"
                if scope.expected is None
                else f"缺 {len(scope.missing)} 个交易日"
                if scope.missing
                else "暂无可交易日"
            )
            # A valid but incomplete primary response gets one cross-check with the backup.
            retry = error or (scope.missing and source == "eastmoney" and backup and attempt == 1)
            if retry and attempt < db.MAX_ATTEMPTS:
                state = "pending"
                ready = now + 5 * 2 ** (attempt - 1)
            else:
                state = "partial" if scope.count or not error else "failed"
        db.save_result(c, (code, years), now, scope, state, reason, source, attempt, ready, today.isoformat())
        if error:
            log.warning(
                "history code=%s source=%s attempt=%d state=%s reason=%s", code, source, attempt, state, error
            )


async def history_step(provider, backup=None):
    today = datetime.now(CN_TZ).date()
    job = await asyncio.to_thread(prepare, int(time.time()), today, backup is not None)
    if job == "finish":
        await asyncio.to_thread(finish, today)
        return False
    if not job or job == "local":
        return job == "local"
    code, years, _, source, stock, scope = job
    current = backup if source == "baostock" else provider
    error, block = None, 0
    bars, halted = [], set()
    try:
        async with asyncio.timeout(26):
            rows = await current.fetch_kline(
                code, *stock, years * 250 + 1, start_day=scope.start, end_day=scope.end
            )
        bars, halted = validate(rows, scope, code, source)
        if scope.expected is None:
            bars = sorted(bars, key=lambda r: r[1])[-years * 250 :]
        if scope.expected is None and not bars and scope.count and rows:
            # Stale calendar: a reply containing only existing rows is not an outage.
            error = None
        elif not bars and not halted:
            error = "源返回空数据" if not rows else "没有有效新增日线"
    except Exception as exc:
        error, block = failure(exc)
    await asyncio.to_thread(
        commit, job, today, int(time.time()), bars, halted, error, block, backup is not None
    )
    return True


def save_metadata(today, days, stocks, note):
    with connection() as c:
        if days:
            c.executemany("INSERT OR IGNORE INTO sessions VALUES(?)", ((day,) for day in days))
        if stocks:
            c.executemany("INSERT OR REPLACE INTO history_ipo VALUES(?,?)", stocks)
        c.execute(
            "UPDATE history_run SET metadata_day=?,metadata_note=?",
            (today.isoformat() if days else None, note),
        )


async def metadata(backup, today):
    start = (today - timedelta(days=2550)).isoformat()
    try:
        days, stocks = await backup.request("", start, today.isoformat())
        days = sorted({date.fromisoformat(d).isoformat() for d in days if start <= d <= today.isoformat()})
        if len(days) < 1250 or (today - date.fromisoformat(days[-1])).days > 15:
            raise ValueError("calendar incomplete")
        listings = [
            (s[3:], date.fromisoformat(d).isoformat())
            for s, d in stocks.items()
            if len(s) == 9 and s[3:].isdigit() and symbol(s[3:]) == s and d <= today.isoformat()
        ]
        await asyncio.to_thread(
            save_metadata, today, days, listings, None if listings else "未取得上市日期，按完整窗口核验"
        )
    except Exception as exc:
        reason, _ = failure(exc)
        log.warning("history metadata unavailable reason=%s", reason)
        await asyncio.to_thread(
            save_metadata, today, [], [], "日历和上市日期同步失败，沿用本地记录 · " + reason
        )


def worker_state():
    with connection() as c:
        run = c.execute("SELECT metadata_day,next_at FROM history_run").fetchone()
        until = c.execute("SELECT cooldown FROM history_source WHERE name='baostock'").fetchone()[0]
        return db.active(c), run[0], run[1], until


async def download_history():
    primary, backup = EastmoneyHistoryProvider(), BaoHistory()
    retry_meta = 0
    try:
        with connection() as c:
            c.execute("UPDATE history_run SET current=NULL,source=NULL WHERE current IS NOT NULL")
        while True:
            running, synced, next_at, until = await asyncio.to_thread(worker_state)
            now = time.time()
            today = datetime.now(CN_TZ).date()
            if not running:
                await backup.close()
                await asyncio.sleep(4)
            elif synced != today.isoformat() and now >= max(retry_meta, until):
                retry_meta = now + 3600
                await metadata(backup, today)
            elif next_at > now:
                await asyncio.sleep(min(3, next_at - now))
            else:
                working = await history_step(primary, backup)
                await asyncio.sleep(0.02 if working else 2)
    finally:
        await backup.close()
