"""Queries used by watchlists, history scheduling and minute replay."""

import sqlite3


def known(c: sqlite3.Connection, code: str) -> bool:
    return c.execute("SELECT 1 FROM market_observations WHERE code=? LIMIT 1", (code,)).fetchone() is not None


def favorite(c: sqlite3.Connection, code: str, add: bool) -> None:
    statement = "INSERT OR IGNORE INTO favorites VALUES(?)" if add else "DELETE FROM favorites WHERE code=?"
    c.execute(statement, (code,))


def enqueue(c: sqlite3.Connection, years: int) -> bool:
    if not c.execute("SELECT 1 FROM market_observations LIMIT 1").fetchone():
        return False
    c.execute(
        """INSERT INTO history_queue SELECT code,?,'pending',0 FROM market_observations
        WHERE trade_date=(SELECT max(trade_date) FROM market_observations)
        ON CONFLICT(code) DO UPDATE SET years=excluded.years,state='pending'
        WHERE history_queue.years<excluded.years""",
        (years,),
    )
    return True


def control(c: sqlite3.Connection, action: str) -> None:
    if action == "retry":
        c.execute("UPDATE history_queue SET state='pending' WHERE state='failed'")
    c.execute("INSERT OR REPLACE INTO history_state VALUES(1,?)", (int(action != "pause"),))


def bars(c: sqlite3.Connection, code: str):
    return [dict(r) for r in c.execute("SELECT day,close FROM bars WHERE code=? ORDER BY day", (code,))]


def frames(c: sqlite3.Connection, day: str):
    return c.execute("SELECT m,data FROM archive WHERE day=? ORDER BY m", (day,))
