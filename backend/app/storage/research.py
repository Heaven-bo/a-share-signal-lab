"""Queries used by watchlists, history scheduling and minute replay."""

import sqlite3
import time


def known(c: sqlite3.Connection, code: str) -> bool:
    return c.execute("SELECT 1 FROM market_observations WHERE code=? LIMIT 1", (code,)).fetchone() is not None


def favorite(c: sqlite3.Connection, code: str, add: bool) -> None:
    statement = "INSERT OR IGNORE INTO favorites VALUES(?)" if add else "DELETE FROM favorites WHERE code=?"
    c.execute(statement, (code,))


def enqueue(c: sqlite3.Connection, years: int) -> bool:
    if not c.execute("SELECT 1 FROM market_observations LIMIT 1").fetchone():
        return False
    if not c.execute("SELECT 1 FROM history_queue WHERE state='pending'").fetchone():
        c.execute(
            "UPDATE history_queue SET state='pending' WHERE years=? AND state IN ('done','partial')", (years,)
        )
    c.execute(
        """DELETE FROM history_detail WHERE code IN (
             SELECT q.code FROM history_queue q JOIN market_observations m USING(code)
             WHERE q.years<? AND m.trade_date=(SELECT max(trade_date) FROM market_observations))""",
        (years,),
    )
    # Recheck existing bars locally on a fresh run. Keep retry budgets across pause/resume.
    c.execute(
        """INSERT INTO history_queue SELECT code,?,'pending',0 FROM market_observations
        WHERE trade_date=(SELECT max(trade_date) FROM market_observations)
        ON CONFLICT(code) DO UPDATE SET years=excluded.years,state='pending'
        WHERE history_queue.years<excluded.years""",
        (years,),
    )
    return True


def control(c: sqlite3.Connection, action: str) -> None:
    if action in ("retry", "repair"):
        state = "failed" if action == "retry" else "partial"
        c.execute("UPDATE history_queue SET state='pending' WHERE state=?", (state,))
    if action != "pause":
        c.execute("""DELETE FROM history_detail WHERE code IN
                (SELECT code FROM history_queue WHERE state='pending') AND ready=0""")
        c.execute("UPDATE history_run SET started=? WHERE id=1", (int(time.time()),))
    c.execute("INSERT OR REPLACE INTO history_state VALUES(1,?)", (int(action != "pause"),))


def bars(c: sqlite3.Connection, code: str):
    return [dict(r) for r in c.execute("SELECT day,close FROM bars WHERE code=? ORDER BY day", (code,))]


def frames(c: sqlite3.Connection, day: str):
    return c.execute("SELECT m,data FROM archive WHERE day=? ORDER BY m", (day,))
