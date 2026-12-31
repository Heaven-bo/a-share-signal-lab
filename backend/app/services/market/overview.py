from __future__ import annotations

import math
from statistics import mean
from typing import Any

from app.common import _round
from app.storage.database import connection
from app.storage.market import (
    _daily_series,
    _follow_through,
    _recent_trade_dates,
    _recurring_signals,
    _sectors,
    _signals,
    _today_summary,
)


def _comparison(series: list[dict[str, Any]]) -> dict[str, Any]:
    if not series:
        return {"available": False}
    current = series[-1]
    prior = series[:-1]
    if not prior:
        return {
            "available": False,
            "message": "正在积累历史快照，至少需要两个交易日才会生成对比结论。",
        }
    limit_values = [float(row["limit_up_count"] or 0) for row in prior]
    gainer_values = [float(row["gainers_5_count"] or 0) for row in prior]
    current_limit = float(current["limit_up_count"] or 0)
    current_gainer = float(current["gainers_5_count"] or 0)
    limit_avg = mean(limit_values)
    gainer_avg = mean(gainer_values)
    std = math.sqrt(sum((x - limit_avg) ** 2 for x in limit_values) / len(limit_values))
    z_score = (current_limit - limit_avg) / std if std > 0 else 0.0
    percentile = sum(x <= current_limit for x in limit_values) / len(limit_values) * 100
    return {
        "available": True,
        "lookback_days": len(prior),
        "limit_up_average": _round(limit_avg, 1),
        "gainers_5_average": _round(gainer_avg, 1),
        "limit_up_delta": _round(current_limit - limit_avg, 1),
        "gainers_5_delta": _round(current_gainer - gainer_avg, 1),
        "limit_up_z_score": _round(z_score, 2),
        "limit_up_percentile": _round(percentile, 0),
    }


def _insights(
    today: dict[str, Any], comparison: dict[str, Any], sectors: list[dict[str, Any]], follow: dict[str, Any]
) -> list[str]:
    insights: list[str] = []
    breadth = today.get("gainers_5_breadth_pct", 0)
    if comparison.get("available"):
        z = comparison["limit_up_z_score"]
        if z >= 1:
            insights.append(
                f"涨停家数较近 {comparison['lookback_days']} 日均值高 {comparison['limit_up_delta']:+.1f} 家，强势扩散明显。"
            )
        elif z <= -1:
            insights.append(
                f"涨停家数较近 {comparison['lookback_days']} 日均值低 {abs(comparison['limit_up_delta']):.1f} 家，情绪强度偏弱。"
            )
        else:
            insights.append("涨停家数处于近期常态区间，宜结合行业集中度而非只看绝对数量。")
    else:
        insights.append("系统正在积累日度样本；当前已可观察盘中强势股，历史基线会随采集自动形成。")
    insights.append(f"涨幅超过 5% 的股票占主板样本 {breadth:.2f}%，用于衡量强势信号的市场广度。")
    if sectors:
        lead = sectors[0]
        insights.append(
            f"当前强势最集中于「{lead['industry']}」：{lead['limit_up_count']} 家涨停、{lead['gainers_5_count']} 家涨超 5%。"
        )
    if follow.get("available"):
        win_rate = follow.get("next_day_win_rate_pct") or 0
        insights.append(
            f"历史信号次日上涨率为 {win_rate:.1f}%（样本 {follow['sample_size']} 个），仅作复盘校验，不构成预测。"
        )
    return insights


def overview():
    """First paint: latest quote stats and intraday breadth, no history or stock lists."""
    with connection() as conn:
        conn.execute("BEGIN")
        dates = _recent_trade_dates(conn, 1)
        if not dates:
            return {"day": None, "today": None, "trend": []}
        day = dates[-1]
        trend = [
            dict(row)
            for row in conn.execute("SELECT m,breadth,score FROM mood WHERE day=? ORDER BY m", (day,))
        ]
        return {"day": day, "today": _today_summary(conn, day), "trend": trend}


def dashboard(window: int = 20) -> dict[str, Any]:
    with connection() as conn:
        conn.execute("BEGIN")  # Pin all reads to the same SQLite snapshot.
        dates = _recent_trade_dates(conn, window)
        if not dates:
            return {
                "meta": {"status": "waiting", "message": "尚无行情快照，服务启动后会自动开始采集。"},
                "today": None,
                "history": [],
                "sectors": [],
                "signals": [],
                "comparison": {"available": False},
                "recurring": [],
                "follow_through": {"available": False},
                "insights": [],
            }
        trade_date = dates[-1]
        series = _daily_series(conn, dates)
        today = _today_summary(conn, trade_date)
        sectors = _sectors(conn, trade_date)
        comparison = _comparison(series)
        follow = _follow_through(conn, dates)
        latest_run = conn.execute(
            "SELECT status, completed_at, stock_count, signal_count, message FROM refresh_runs ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return {
            "meta": {
                "status": "ready",
                "trade_date": trade_date,
                "window_days": len(dates),
                "latest_run": dict(latest_run) if latest_run else None,
            },
            "today": today,
            "history": series,
            "sectors": sectors,
            "signals": _signals(conn, trade_date, limit=None),
            "comparison": comparison,
            "recurring": _recurring_signals(conn, dates),
            "follow_through": follow,
            "insights": _insights(today, comparison, sectors, follow),
        }


def stock_signals(category: str = "all", limit: int = 100) -> dict[str, Any]:
    with connection() as conn:
        conn.execute("BEGIN")  # Pin all reads to the same SQLite snapshot.
        dates = _recent_trade_dates(conn, 1)
        if not dates:
            return {"trade_date": None, "items": []}
        return {"trade_date": dates[-1], "items": _signals(conn, dates[-1], category, limit)}
