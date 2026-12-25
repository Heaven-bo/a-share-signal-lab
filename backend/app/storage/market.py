from __future__ import annotations

import sqlite3
from typing import Any

from app.common import _round


def _rows_as_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(row) for row in rows]


def _recent_trade_dates(conn: sqlite3.Connection, days: int) -> list[str]:
    rows = conn.execute(
        "SELECT DISTINCT trade_date FROM market_observations ORDER BY trade_date DESC LIMIT ?",
        (max(1, min(days, 250)),),
    ).fetchall()
    return list(reversed([row["trade_date"] for row in rows]))


def _daily_series(conn: sqlite3.Connection, dates: list[str]) -> list[dict[str, Any]]:
    if not dates:
        return []
    placeholders = ",".join("?" for _ in dates)
    rows = conn.execute(
        f"""
        SELECT
            mo.trade_date,
            COUNT(*) AS universe_count,
            SUM(CASE WHEN ds.is_limit_up = 1 THEN 1 ELSE 0 END) AS limit_up_count,
            SUM(CASE WHEN mo.pct_change > 5 THEN 1 ELSE 0 END) AS gainers_5_count,
            ROUND(AVG(mo.pct_change), 3) AS average_pct_change,
            ROUND(AVG(CASE WHEN mo.pct_change > 5 THEN mo.pct_change END), 3) AS signal_average_pct_change,
            ROUND(SUM(COALESCE(mo.amount, 0)) / 100000000, 2) AS total_amount_billion
        FROM market_observations mo
        LEFT JOIN daily_signals ds ON ds.trade_date = mo.trade_date AND ds.code = mo.code
        WHERE mo.trade_date IN ({placeholders})
        GROUP BY mo.trade_date
        ORDER BY mo.trade_date
        """,
        dates,
    ).fetchall()
    return _rows_as_dicts(rows)


def _today_summary(conn: sqlite3.Connection, trade_date: str) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT
            COUNT(*) AS universe_count,
            SUM(CASE WHEN ds.is_limit_up = 1 THEN 1 ELSE 0 END) AS limit_up_count,
            SUM(CASE WHEN mo.pct_change > 5 THEN 1 ELSE 0 END) AS gainers_5_count,
            ROUND(AVG(mo.pct_change), 3) AS average_pct_change,
            ROUND(AVG(CASE WHEN mo.pct_change > 5 THEN mo.pct_change END), 3) AS signal_average_pct_change,
            ROUND(SUM(COALESCE(mo.amount, 0)) / 100000000, 2) AS total_amount_billion,
            MAX(mo.captured_at) AS captured_at
        FROM market_observations mo
        LEFT JOIN daily_signals ds ON ds.trade_date = mo.trade_date AND ds.code = mo.code
        WHERE mo.trade_date = ?
        """,
        (trade_date,),
    ).fetchone()
    result = dict(row) if row else {}
    universe = result.get("universe_count") or 0
    gainers = result.get("gainers_5_count") or 0
    limit_ups = result.get("limit_up_count") or 0
    result["gainers_5_ex_limit_up"] = max(0, gainers - limit_ups)
    result["gainers_5_breadth_pct"] = _round(gainers / universe * 100, 2) if universe else 0
    return result


def _sectors(conn: sqlite3.Connection, trade_date: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT
            COALESCE(NULLIF(mo.industry, ''), '未分类') AS industry,
            SUM(CASE WHEN ds.is_limit_up = 1 THEN 1 ELSE 0 END) AS limit_up_count,
            SUM(CASE WHEN mo.pct_change > 5 THEN 1 ELSE 0 END) AS gainers_5_count,
            ROUND(AVG(CASE WHEN mo.pct_change > 5 THEN mo.pct_change END), 2) AS average_signal_pct_change,
            ROUND(SUM(CASE WHEN mo.pct_change > 5 THEN COALESCE(mo.amount, 0) ELSE 0 END) / 100000000, 2) AS signal_amount_billion
        FROM market_observations mo
        LEFT JOIN daily_signals ds ON ds.trade_date = mo.trade_date AND ds.code = mo.code
        WHERE mo.trade_date = ?
        GROUP BY COALESCE(NULLIF(mo.industry, ''), '未分类')
        HAVING gainers_5_count > 0
        ORDER BY limit_up_count DESC, gainers_5_count DESC, signal_amount_billion DESC
        LIMIT 12
        """,
        (trade_date,),
    ).fetchall()
    return _rows_as_dicts(rows)


def _signals(
    conn: sqlite3.Connection, trade_date: str, category: str = "all", limit: int = 100
) -> list[dict[str, Any]]:
    where = ""
    if category == "limit_up":
        where = "AND ds.is_limit_up = 1"
    elif category == "gainers_5":
        where = "AND ds.is_gt5 = 1"
    rows = conn.execute(
        f"""
        SELECT
            ds.code, ds.name, COALESCE(ds.industry, '未分类') AS industry,
            ds.is_limit_up, ds.is_gt5, ds.first_seen_at, ds.last_seen_at,
            ds.highest_pct_change, mo.price, mo.pct_change, mo.amount, mo.turnover_rate,
            mo.amplitude, mo.open_price, mo.high_price, mo.low_price
        FROM daily_signals ds
        LEFT JOIN market_observations mo ON mo.trade_date = ds.trade_date AND mo.code = ds.code
        WHERE ds.trade_date = ? {where}
        ORDER BY ds.is_limit_up DESC, mo.pct_change DESC, mo.amount DESC
        LIMIT ?
        """,
        (trade_date, max(1, min(limit, 500))),
    ).fetchall()
    return _rows_as_dicts(rows)


def _recurring_signals(conn: sqlite3.Connection, dates: list[str]) -> list[dict[str, Any]]:
    if not dates:
        return []
    placeholders = ",".join("?" for _ in dates)
    rows = conn.execute(
        f"""
        SELECT
            ds.code, MAX(ds.name) AS name, COALESCE(MAX(ds.industry), '未分类') AS industry,
            COUNT(DISTINCT ds.trade_date) AS signal_days,
            SUM(ds.is_limit_up) AS limit_up_days,
            MAX(ds.latest_pct_change) AS latest_pct_change
        FROM daily_signals ds
        WHERE ds.trade_date IN ({placeholders})
        GROUP BY ds.code
        HAVING COUNT(DISTINCT ds.trade_date) >= 2
        ORDER BY signal_days DESC, limit_up_days DESC, latest_pct_change DESC
        LIMIT 12
        """,
        dates,
    ).fetchall()
    return _rows_as_dicts(rows)


def _follow_through(conn: sqlite3.Connection, dates: list[str]) -> dict[str, Any]:
    if len(dates) < 2:
        return {"available": False, "message": "等待下一个交易日，才能验证信号的次日表现。"}
    placeholders = ",".join("?" for _ in dates[:-1])
    row = conn.execute(
        f"""
        WITH selected_signals AS (
            SELECT ds.trade_date, ds.code, ds.is_limit_up, ds.is_gt5
            FROM daily_signals ds
            WHERE ds.trade_date IN ({placeholders})
        ), next_dates AS (
            SELECT s.*, (
                SELECT MIN(mo2.trade_date)
                FROM market_observations mo2
                WHERE mo2.trade_date > s.trade_date
            ) AS next_trade_date
            FROM selected_signals s
        )
        SELECT
            COUNT(*) AS sample_size,
            ROUND(AVG(next_mo.pct_change), 3) AS next_day_average_pct_change,
            ROUND(AVG(CASE WHEN next_mo.pct_change > 0 THEN 1.0 ELSE 0.0 END) * 100, 1) AS next_day_win_rate_pct,
            ROUND(AVG(CASE WHEN n.is_limit_up = 1 THEN next_mo.pct_change END), 3) AS limit_up_next_day_average_pct_change,
            ROUND(AVG(CASE WHEN n.is_limit_up = 1 AND next_mo.pct_change > 0 THEN 1.0 ELSE 0.0 END) * 100, 1) AS limit_up_next_day_win_rate_pct
        FROM next_dates n
        JOIN market_observations next_mo ON next_mo.trade_date = n.next_trade_date AND next_mo.code = n.code
        """,
        dates[:-1],
    ).fetchone()
    result = dict(row) if row else {}
    if not result or not result.get("sample_size"):
        return {"available": False, "message": "历史样本不足，暂不能计算次日验证。"}
    result["available"] = True
    return result
