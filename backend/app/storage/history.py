"""Coverage, scheduling state and diagnostics for the single NAS backfill worker."""

import time
from dataclasses import dataclass
from datetime import timedelta

from app.storage.database import connection

SOURCES = ("eastmoney", "baostock")
MAX_ATTEMPTS = 4
COOLDOWN = 900


@dataclass
class Coverage:
    count: int
    expected: int | None
    missing: list[str]
    start: str
    end: str
    known: set[str]

    @property
    def complete(self):
        return self.expected is not None and not self.missing and self.count > 0


def coverage(c, code, years, today):
    limit = 250 * years
    end = (today - timedelta(days=1)).isoformat()
    listing = c.execute("SELECT day FROM history_ipo WHERE code=?", (code,)).fetchone()
    ipo = listing[0] if listing else ""
    calendar = [
        row[0]
        for row in c.execute("SELECT day FROM sessions WHERE day<=? ORDER BY day DESC LIMIT ?", (end, limit))
    ][::-1]
    recent = c.execute("SELECT max(day) FROM sessions").fetchone()[0]
    confirmed = c.execute("SELECT metadata_day FROM history_run WHERE id=1").fetchone()[0]
    valid = bool(
        calendar
        and ((recent or "") >= end or confirmed == today.isoformat())
        and (len(calendar) == limit or ipo and calendar[0] <= ipo)
    )
    start = max(ipo, calendar[0] if valid else (today - timedelta(days=2 * limit + 30)).isoformat())
    good = {
        r[0]
        for r in c.execute(
            """SELECT day FROM bars WHERE code=? AND day BETWEEN ? AND ?
            AND close>0 AND volume>0 AND open>0 AND low>0 AND high>=max(open,close) AND low<=min(open,close)
            AND amount>0 ORDER BY day DESC LIMIT ?""",
            (code, start, end, limit),
        )
    }
    halted = {
        r[0]
        for r in c.execute(
            "SELECT day FROM history_halt WHERE code=? AND day BETWEEN ? AND ?", (code, start, end)
        )
    }
    if not valid:
        return Coverage(len(good), None, [], start, end, good | halted)
    expected = [d for d in calendar if d >= start and d not in halted]
    missing = [d for d in expected if d not in good]
    return Coverage(
        len(expected) - len(missing),
        len(expected),
        missing,
        missing[0] if missing else start,
        missing[-1] if missing else end,
        good | halted,
    )


def active(c):
    return bool(c.execute("SELECT 1 FROM history_state WHERE active=1").fetchone())


def status():
    now = int(time.time())
    with connection() as c:
        c.execute("BEGIN")
        run = dict(c.execute("SELECT * FROM history_run WHERE id=1").fetchone())
        counts = [
            dict(r)
            for r in c.execute("""SELECT years,state,count(*) n,sum(rows) records
           FROM history_queue GROUP BY years,state ORDER BY years,state""")
        ]
        pending = sum(r["n"] for r in counts if r["state"] == "pending")
        running = active(c)
        sources = [dict(r) for r in c.execute("SELECT * FROM history_source ORDER BY name DESC")]
        issues = [
            dict(r)
            for r in c.execute("""SELECT q.code,q.years,q.state,q.rows,d.source,d.attempts,
            d.expected,d.first_gap,d.checked,d.reason,d.ready FROM history_queue q
            LEFT JOIN history_detail d USING(code)
            WHERE q.state IN ('failed','partial') OR (q.state='pending' AND d.attempts>0)
            ORDER BY d.checked DESC,q.code LIMIT 30""")
        ]
        errors = [dict(r) for r in c.execute("SELECT * FROM history_events ORDER BY id DESC LIMIT 10")]
        finished = c.execute(
            """SELECT count(*) FROM history_detail d JOIN history_queue q USING(code)
            WHERE q.state!='pending' AND checked>=?""",
            (max(run["started"] or 0, now - 300),),
        ).fetchone()[0]
        wait = c.execute("""SELECT min(coalesce(d.ready,0)) FROM history_queue q
                LEFT JOIN history_detail d USING(code) WHERE state='pending'""").fetchone()[0]
        wake = max(wait or 0, run["next_at"] or 0, min(s["cooldown"] for s in sources))
        elapsed = min(300, now - (run["started"] or now))
        speed = round(finished * 60 / elapsed, 2) if running and elapsed >= 10 and finished else None
        return dict(
            active=running,
            now=now,
            counts=counts,
            sources=sources,
            issues=issues,
            errors=errors,
            current=run["current"],
            source=run["source"],
            metadata=run["metadata_note"],
            next_at=wake if running and pending and wake > now else None,
            speed=speed,
            eta=round(pending * 60 / speed) + max(0, wake - now) if speed and pending else None,
        )


def record_source(c, name, now, error, block=0):
    if not error:
        c.execute(
            """UPDATE history_source SET streak=0,cooldown=0,delay=max(2,delay*0.8),changed=?
            WHERE name=?""",
            (now, name),
        )
        return
    row = c.execute("SELECT streak,cooldown FROM history_source WHERE name=?", (name,)).fetchone()
    streak = row[0] + 1
    until = now + max(COOLDOWN, block) if streak >= 5 or row[1] or block else 0
    c.execute(
        """UPDATE history_source SET streak=?,cooldown=?,delay=min(30,delay*2),last_error=?,changed=?
        WHERE name=?""",
        (streak, until, error, now, name),
    )


def save_result(c, job, now, scope, state, reason, source, attempts, ready=0, asof=None):
    code, years = job
    c.execute(
        "UPDATE history_queue SET state=?,rows=? WHERE code=? AND years=?", (state, scope.count, code, years)
    )
    c.execute(
        """INSERT OR REPLACE INTO history_detail
        (code,attempts,ready,source,reason,checked,expected,first_gap,asof) VALUES(?,?,?,?,?,?,?,?,?)""",
        (
            code,
            attempts,
            ready,
            source,
            reason,
            now,
            scope.expected,
            scope.missing[0] if scope.missing else None,
            asof,
        ),
    )
    if reason and attempts:
        c.execute(
            "INSERT INTO history_events(stamp,code,source,attempt,reason) VALUES(?,?,?,?,?)",
            (now, code, source, attempts, reason),
        )
        c.execute("DELETE FROM history_events WHERE id<=(SELECT max(id)-500 FROM history_events)")
    c.execute("UPDATE history_run SET current=NULL,source=NULL WHERE id=1")
