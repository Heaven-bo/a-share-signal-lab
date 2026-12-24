"""将行情快照转化为可解释的强势股分析指标。"""

from __future__ import annotations

import math
import sqlite3
from statistics import mean, median
from typing import Any

from .database import connection
from .intraday import rank


def _round(value: float | None, digits: int = 2) -> float | None:
    return round(value, digits) if value is not None else None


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


def _signals(conn: sqlite3.Connection, trade_date: str, category: str = "all", limit: int = 100) -> list[dict[str, Any]]:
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


def _insights(today: dict[str, Any], comparison: dict[str, Any], sectors: list[dict[str, Any]], follow: dict[str, Any]) -> list[str]:
    insights: list[str] = []
    breadth = today.get("gainers_5_breadth_pct", 0)
    if comparison.get("available"):
        z = comparison["limit_up_z_score"]
        if z >= 1:
            insights.append(f"涨停家数较近 {comparison['lookback_days']} 日均值高 {comparison['limit_up_delta']:+.1f} 家，强势扩散明显。")
        elif z <= -1:
            insights.append(f"涨停家数较近 {comparison['lookback_days']} 日均值低 {abs(comparison['limit_up_delta']):.1f} 家，情绪强度偏弱。")
        else:
            insights.append("涨停家数处于近期常态区间，宜结合行业集中度而非只看绝对数量。")
    else:
        insights.append("系统正在积累日度样本；当前已可观察盘中强势股，历史基线会随采集自动形成。")
    insights.append(f"涨幅超过 5% 的股票占主板样本 {breadth:.2f}%，用于衡量强势信号的市场广度。")
    if sectors:
        lead = sectors[0]
        insights.append(f"当前强势最集中于「{lead['industry']}」：{lead['limit_up_count']} 家涨停、{lead['gainers_5_count']} 家涨超 5%。")
    if follow.get("available"):
        win_rate = follow.get("next_day_win_rate_pct") or 0
        insights.append(f"历史信号次日上涨率为 {win_rate:.1f}%（样本 {follow['sample_size']} 个），仅作复盘校验，不构成预测。")
    return insights


def dashboard(window: int = 20) -> dict[str, Any]:
    with connection() as conn:
        dates = _recent_trade_dates(conn, window)
        if not dates:
            return {
                "meta": {"status": "waiting", "message": "尚无行情快照，服务启动后会自动开始采集。"},
                "today": None, "history": [], "sectors": [], "signals": [],
                "comparison": {"available": False}, "recurring": [],
                "follow_through": {"available": False}, "insights": [],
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
                "status": "ready", "trade_date": trade_date,
                "window_days": len(dates), "latest_run": dict(latest_run) if latest_run else None,
            },
            "today": today,
            "history": series,
            "sectors": sectors,
            "signals": _signals(conn, trade_date, limit=100),
            "comparison": comparison,
            "recurring": _recurring_signals(conn, dates),
            "follow_through": follow,
            "insights": _insights(today, comparison, sectors, follow),
        }


def stock_signals(category: str = "all", limit: int = 100) -> dict[str, Any]:
    with connection() as conn:
        dates = _recent_trade_dates(conn, 1)
        if not dates:
            return {"trade_date": None, "items": []}
        return {"trade_date": dates[-1], "items": _signals(conn, dates[-1], category, limit)}


# ---------- 市场专业维度分析 ----------


def _is_main_board(code: str) -> bool:
    """判断代码是否为主板（不含科创板/创业板/北交所）。"""
    if not code:
        return False
    return code.startswith(("600", "601", "603", "605", "000", "001", "002", "003"))


def _industry_metrics(conn: sqlite3.Connection, trade_date: str) -> list[dict[str, Any]]:
    """按行业聚合核心指标，作为多个图表的共用数据源。"""
    rows = conn.execute(
        """
        SELECT
            COALESCE(NULLIF(mo.industry, ''), '未分类') AS industry,
            COUNT(*) AS stock_count,
            SUM(CASE WHEN ds.is_limit_up = 1 THEN 1 ELSE 0 END) AS limit_up_count,
            SUM(CASE WHEN mo.pct_change > 5 THEN 1 ELSE 0 END) AS gainer_count,
            SUM(CASE WHEN mo.pct_change < -5 THEN 1 ELSE 0 END) AS loser_count,
            ROUND(AVG(mo.pct_change), 3) AS avg_pct_change,
            ROUND(AVG(mo.turnover_rate), 3) AS avg_turnover,
            ROUND(SUM(COALESCE(mo.amount, 0)) / 100000000, 2) AS total_amount_billion,
            ROUND(MAX(mo.pct_change), 2) AS max_pct_change,
            ROUND(MIN(mo.pct_change), 2) AS min_pct_change
        FROM market_observations mo
        LEFT JOIN daily_signals ds ON ds.trade_date = mo.trade_date AND ds.code = mo.code
        WHERE mo.trade_date = ?
        GROUP BY COALESCE(NULLIF(mo.industry, ''), '未分类')
        """,
        (trade_date,),
    ).fetchall()
    items = _rows_as_dicts(rows)
    # 归一化热度分：涨幅方向很重要，强势行业才应该排前。
    if items:
        max_abs_avg = max(0.01, max(abs(i["avg_pct_change"] or 0) for i in items))
        max_limit = max(1, max((i["limit_up_count"] or 0) for i in items))
        max_gainer = max(1, max((i["gainer_count"] or 0) for i in items))
        max_amount = max(0.01, max((i["total_amount_billion"] or 0) for i in items))
        for i in items:
            avg = i["avg_pct_change"] or 0
            # 基础分为带方向的涨幅；再叠加涨停、强势股、成交额加分
            base = 40 * avg / max_abs_avg
            bonus = 0.0
            if max_limit:
                bonus += 20 * (i["limit_up_count"] or 0) / max_limit
            if max_gainer:
                bonus += 20 * (i["gainer_count"] or 0) / max_gainer
            if max_amount:
                bonus += 20 * (i["total_amount_billion"] or 0) / max_amount
            i["heat_score"] = round(base + bonus, 2)
    return sorted(items, key=lambda x: x["heat_score"], reverse=True)


def _industry_thermometer(metrics: list[dict[str, Any]]) -> dict[str, Any]:
    """行业温度计：按热度分排序，给出领涨/领跌行业。"""
    top = metrics[:10]
    bottom = sorted(metrics, key=lambda x: x["avg_pct_change"])[:5]
    if not top:
        return {"summary": "暂无行业数据", "items": []}
    lead = top[0]
    summary = (
        f"今日行业热度最高为「{lead['industry']}」，平均涨幅 {lead['avg_pct_change']:+.2f}%，"
        f"涨停 {lead['limit_up_count']} 家，资金成交 {lead['total_amount_billion']:.1f} 亿。"
    )
    return {
        "summary": summary,
        "top": top,
        "bottom": bottom,
    }


def _hot_themes(metrics: list[dict[str, Any]]) -> dict[str, Any]:
    """热门主题：当前没有外部概念数据源，用行业维度近似。"""
    hot = [i for i in metrics if (i["gainer_count"] or 0) > 0][:12]
    if not hot:
        return {"summary": "今日暂无热门主题", "items": []}
    lead = hot[0]
    summary = (
        f"强势主题集中在「{lead['industry']}」等 {len(hot)} 个行业，"
        f"以涨超 5% 家数和涨停家数衡量主题热度。"
    )
    return {"summary": summary, "items": hot}


def _retail_concentration(conn: sqlite3.Connection, trade_date: str) -> dict[str, Any]:
    """游资集中板块：高换手 + 强势涨幅 + 中小成交额的行业。"""
    rows = conn.execute(
        """
        SELECT
            COALESCE(NULLIF(mo.industry, ''), '未分类') AS industry,
            COUNT(*) AS stock_count,
            SUM(CASE WHEN mo.pct_change > 5 THEN 1 ELSE 0 END) AS gainer_count,
            SUM(CASE WHEN ds.is_limit_up = 1 THEN 1 ELSE 0 END) AS limit_up_count,
            ROUND(AVG(mo.pct_change), 3) AS avg_pct_change,
            ROUND(AVG(mo.turnover_rate), 3) AS avg_turnover,
            ROUND(SUM(COALESCE(mo.amount, 0)) / 100000000, 2) AS total_amount_billion
        FROM market_observations mo
        LEFT JOIN daily_signals ds ON ds.trade_date = mo.trade_date AND ds.code = mo.code
        WHERE mo.trade_date = ?
        GROUP BY COALESCE(NULLIF(mo.industry, ''), '未分类')
        HAVING avg_turnover > 3.0 AND gainer_count > 0
        ORDER BY avg_turnover DESC, avg_pct_change DESC
        LIMIT 12
        """,
        (trade_date,),
    ).fetchall()
    items = _rows_as_dicts(rows)
    if not items:
        return {"summary": "今日未检测到明显游资集中板块", "items": []}
    lead = items[0]
    summary = (
        f"游资活跃板块为「{lead['industry']}」，平均换手 {lead['avg_turnover']:.2f}%，"
        f"涨超 5% 共 {lead['gainer_count']} 家，短线情绪浓厚。"
    )
    return {"summary": summary, "items": items}


def _main_board_hot_stocks(conn: sqlite3.Connection, trade_date: str, hot_industries: list[str]) -> dict[str, Any]:
    """对应主板股票：当前热门行业中的主板强势股。"""
    if not hot_industries:
        return {"summary": "暂无热门行业对应的主板股票", "items": []}
    # 先查这些行业当日主板强势股
    industry_placeholders = ",".join("?" for _ in hot_industries)
    rows = conn.execute(
        f"""
        SELECT mo.code, mo.name, mo.industry, mo.pct_change, mo.turnover_rate,
               ROUND(mo.amount / 100000000, 2) AS amount_billion,
               CASE WHEN ds.is_limit_up = 1 THEN 1 ELSE 0 END AS is_limit_up
        FROM market_observations mo
        LEFT JOIN daily_signals ds ON ds.trade_date = mo.trade_date AND ds.code = mo.code
        WHERE mo.trade_date = ?
          AND mo.industry IN ({industry_placeholders})
          AND mo.pct_change > 5
        ORDER BY mo.pct_change DESC, mo.amount DESC
        """,
        (trade_date, *hot_industries),
    ).fetchall()
    items = [dict(row) for row in rows if _is_main_board(row["code"])][:15]
    if not items:
        return {"summary": "热门行业中暂无主板强势股", "items": []}
    lead = items[0]
    summary = (
        f"热门行业主板龙头：{lead['name']}（{lead['code']}），"
        f"涨幅 {lead['pct_change']:+.2f}%，行业 {lead['industry']}。"
    )
    return {"summary": summary, "items": items}


def _capital_preferences(conn: sqlite3.Connection, trade_date: str) -> dict[str, Any]:
    """资金偏好：按成交额分档，看大小票与换手偏好。"""
    row = conn.execute(
        """
        SELECT
            ROUND(AVG(CASE WHEN amount >= (SELECT amount FROM market_observations WHERE trade_date = ? ORDER BY amount DESC LIMIT 1 OFFSET (SELECT COUNT(*) FROM market_observations WHERE trade_date = ?) * 1 / 5 - 1) THEN pct_change END), 3) AS large_cap_avg_pct_change,
            ROUND(AVG(CASE WHEN amount <= (SELECT amount FROM market_observations WHERE trade_date = ? ORDER BY amount ASC LIMIT 1 OFFSET (SELECT COUNT(*) FROM market_observations WHERE trade_date = ?) / 5 - 1) THEN pct_change END), 3) AS small_cap_avg_pct_change,
            ROUND(AVG(CASE WHEN turnover_rate >= (SELECT turnover_rate FROM market_observations WHERE trade_date = ? AND turnover_rate IS NOT NULL ORDER BY turnover_rate DESC LIMIT 1 OFFSET (SELECT COUNT(*) FROM market_observations WHERE trade_date = ? AND turnover_rate IS NOT NULL) * 1 / 5 - 1) THEN pct_change END), 3) AS high_turnover_avg_pct_change,
            ROUND(AVG(CASE WHEN turnover_rate <= (SELECT turnover_rate FROM market_observations WHERE trade_date = ? AND turnover_rate IS NOT NULL ORDER BY turnover_rate ASC LIMIT 1 OFFSET (SELECT COUNT(*) FROM market_observations WHERE trade_date = ? AND turnover_rate IS NOT NULL) / 5 - 1) THEN pct_change END), 3) AS low_turnover_avg_pct_change
        FROM market_observations
        WHERE trade_date = ?
        """,
        (trade_date,) * 9,
    ).fetchone()
    result = dict(row) if row else {}
    large = result.get("large_cap_avg_pct_change") or 0
    small = result.get("small_cap_avg_pct_change") or 0
    high = result.get("high_turnover_avg_pct_change") or 0
    low = result.get("low_turnover_avg_pct_change") or 0
    if large > small:
        summary = f"高成交额标的（头部 20% 平均涨幅 {large:+.2f}%），优于小成交额尾部 {small:+.2f}%。"
    else:
        summary = f"小成交额标的（尾部 20% 平均涨幅 {small:+.2f}%）表现优于大成交额头部 {large:+.2f}%。"
    return {
        "summary": summary,
        "large_cap_avg_pct_change": large,
        "small_cap_avg_pct_change": small,
        "high_turnover_avg_pct_change": high,
        "low_turnover_avg_pct_change": low,
    }


def _chip_concentration(conn: sqlite3.Connection, trade_date: str) -> dict[str, Any]:
    """筹码集中度：无股东户数数据，使用低换手+高涨幅作为潜在集中信号。"""
    rows = conn.execute(
        """
        SELECT code, name, industry, pct_change, turnover_rate, amplitude,
               ROUND(amount / 100000000, 2) AS amount_billion
        FROM market_observations
        WHERE trade_date = ? AND turnover_rate IS NOT NULL AND turnover_rate <= 3.0 AND pct_change > 3
        ORDER BY pct_change DESC, turnover_rate ASC
        LIMIT 15
        """,
        (trade_date,),
    ).fetchall()
    items = _rows_as_dicts(rows)
    if not items:
        return {
            "summary": "当前未检出明显的低换手强势标的（筹码集中为代理指标）。",
            "items": [],
            "note": "真实筹码集中度需股东户数/持仓数据，当前仅通过量价行为推断。",
        }
    summary = (
        f"低换手且强势标的有 {len(items)} 只，如 {items[0]['name']}（{items[0]['code']}）"
        f"涨幅 {items[0]['pct_change']:+.2f}% 而换手仅 {items[0]['turnover_rate']:.2f}%，"
        f"可能反映筹码锁定较好。"
    )
    return {
        "summary": summary,
        "items": items,
        "note": "真实筹码集中度需股东户数/持仓数据，当前仅通过量价行为推断。",
    }


def _hot_events_proxy(metrics: list[dict[str, Any]]) -> dict[str, Any]:
    """热点事件代理：没有外部新闻源，通过异动行业推断潜在事件主题。"""
    # 筛选同时满足涨停>0、平均涨幅>1.5、成交额较大的行业
    candidates = [
        i for i in metrics
        if (i["limit_up_count"] or 0) > 0 and (i["avg_pct_change"] or 0) > 1.5
    ][:8]
    if not candidates:
        return {
            "summary": "当前未通过量价异动推断出明显事件主题。",
            "items": [],
            "note": "热点事件需要外部新闻/公告数据源，此处仅按行业量价异动做主题推断。",
        }
    lead = candidates[0]
    summary = (
        f"通过量价异动推断，今日市场关注主题：「{lead['industry']}」"
        f"（涨停 {lead['limit_up_count']} 家，平均涨幅 {lead['avg_pct_change']:+.2f}%）。"
    )
    return {
        "summary": summary,
        "items": candidates,
        "note": "热点事件需要外部新闻/公告数据源，此处仅按行业量价异动做主题推断。",
    }


def market_insight() -> dict[str, Any]:
    """综合市场专业维度分析。"""
    with connection() as conn:
        dates = _recent_trade_dates(conn, 1)
        if not dates:
            return {
                "meta": {"status": "waiting", "message": "尚无行情快照，服务启动后会自动开始采集。"},
                "industry_thermometer": None,
                "capital_flow": None,
                "hot_themes": None,
                "retail_concentration": None,
                "main_board_hot_stocks": None,
                "capital_preferences": None,
                "chip_concentration": None,
                "hot_events_proxy": None,
            }
        trade_date = dates[-1]
        metrics = _industry_metrics(conn, trade_date)
        hot_industries = [i["industry"] for i in metrics[:8]]
        return {
            "meta": {"status": "ready", "trade_date": trade_date},
            "industry_thermometer": _industry_thermometer(metrics),
            "capital_flow": rank(conn, trade_date),
            "hot_themes": _hot_themes(metrics),
            "retail_concentration": _retail_concentration(conn, trade_date),
            "main_board_hot_stocks": _main_board_hot_stocks(conn, trade_date, hot_industries),
            "capital_preferences": _capital_preferences(conn, trade_date),
            "chip_concentration": _chip_concentration(conn, trade_date),
            "hot_events_proxy": _hot_events_proxy(metrics),
        }


def _correlation(x: list[float], y: list[float]) -> float:
    """Pearson 相关系数。"""
    n = len(x)
    if n < 2:
        return 0.0
    mx = sum(x) / n
    my = sum(y) / n
    cov = sum((xi - mx) * (yi - my) for xi, yi in zip(x, y))
    sx = (sum((xi - mx) ** 2 for xi in x)) ** 0.5
    sy = (sum((yi - my) ** 2 for yi in y)) ** 0.5
    if sx == 0 or sy == 0:
        return 0.0
    return cov / (sx * sy)


def dragon_picks(window: int = 20, top_n: int = 10) -> dict[str, Any]:
    """龙头掘金：多因子动量突破选股模型。

    目标：从当前主板股票中选出上涨概率最高、向上空间最大的 top_n 只标的。

    因子权重：
    - 动量（25%）：近 window 日加权收益，近期权重更高
    - 加速（15%）：近 5 日收益是否呈加速态势
    - 量能（25%）：今日换手 / 成交额相对近 10 日均值放大
    - 行业东风（10%）：所属行业热度分
    - 突破位（10%）：当前价格处于近 20 日区间的位置
    - 波动质量（5%）：偏好中等波动（约 3%）而非死寂或暴动
    - 向上空间（5%）：距前高空间 + 波动率延伸
    - 信号加成（5%）：涨停 / 近 3 日曾涨停额外加分
    """
    window = max(10, min(60, window))
    top_n = max(3, min(50, top_n))

    with connection() as conn:
        dates = _recent_trade_dates(conn, window)
        if not dates:
            return {
                "meta": {"status": "waiting", "message": "尚无行情数据，请等待采集或回填历史。"},
                "items": [],
            }
        trade_date = dates[-1]

        industry_metrics = _industry_metrics(conn, trade_date)
        industry_heat = {i["industry"]: i["heat_score"] for i in industry_metrics}

        placeholders = ",".join("?" for _ in dates)
        rows = conn.execute(
            f"""
            SELECT code, name, industry, trade_date, pct_change, turnover_rate, amplitude, amount, price, high_price, low_price
            FROM market_observations
            WHERE trade_date IN ({placeholders})
            ORDER BY code, trade_date
            """,
            dates,
        ).fetchall()

        stock_series: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            stock_series.setdefault(row["code"], []).append(dict(row))

        candidates: list[dict[str, Any]] = []
        for code, series in stock_series.items():
            if len(series) < 5:
                continue

            series = sorted(series, key=lambda x: x["trade_date"])
            latest = series[-1]
            price = latest["price"] or 0
            if price <= 0:
                continue

            # 动量：线性加权，越近权重越高
            weights = [0.5 + 0.5 * (i / max(1, len(series) - 1)) for i in range(len(series))]
            total_w = sum(weights)
            momentum = sum(w * (r["pct_change"] or 0) for w, r in zip(weights, series)) / total_w

            # 加速：近 5 日收益与日期序号的相关系数
            recent_5 = series[-5:]
            accel = _correlation(list(range(5)), [r["pct_change"] or 0 for r in recent_5])

            # 量能放大
            recent_10 = series[-10:]
            turnover_avg = sum((r["turnover_rate"] or 0) for r in recent_10) / len(recent_10)
            turnover_ratio = (latest["turnover_rate"] or 0) / max(0.01, turnover_avg)
            amount_avg = sum((r["amount"] or 0) for r in recent_10) / len(recent_10)
            amount_ratio = (latest["amount"] or 0) / max(1, amount_avg)

            # 近 20 日区间位置
            recent_20 = series[-20:]
            recent_high = max((r["high_price"] or r["price"] or 0) for r in recent_20)
            recent_low = min((r["low_price"] or r["price"] or 0) for r in recent_20)
            if recent_high > recent_low:
                position = (price - recent_low) / (recent_high - recent_low)
            else:
                position = 0.5

            # 波动率
            returns = [r["pct_change"] or 0 for r in series]
            avg_ret = sum(returns) / len(returns)
            volatility = (sum((r - avg_ret) ** 2 for r in returns) / len(returns)) ** 0.5

            # 向上空间：距前高空间 + 2 倍标准差延伸
            upside_to_high = max(0, (recent_high - price) / price * 100)
            extension = 2 * volatility
            upside_range = max(upside_to_high, extension)

            industry = latest["industry"] or "未分类"
            industry_score = industry_heat.get(industry, 0)

            # 信号加成
            signal_bonus = 0
            if latest["pct_change"] and latest["pct_change"] >= 9.5:
                signal_bonus += 5
            elif latest["pct_change"] and latest["pct_change"] >= 5:
                signal_bonus += 2
            if any((r["pct_change"] or 0) >= 9.5 for r in series[-3:]):
                signal_bonus += 2

            candidates.append({
                "code": code,
                "name": latest["name"],
                "industry": industry,
                "price": price,
                "pct_change": latest["pct_change"] or 0,
                "turnover_rate": latest["turnover_rate"] or 0,
                "momentum": momentum,
                "acceleration": accel,
                "turnover_ratio": turnover_ratio,
                "amount_ratio": amount_ratio,
                "position": position,
                "volatility": volatility,
                "upside_range": upside_range,
                "industry_score": industry_score,
                "signal_bonus": signal_bonus,
            })

        if not candidates:
            return {
                "meta": {"status": "waiting", "message": "可用于评分的股票样本不足。"},
                "items": [],
            }

        def _normalize(values: list[float], higher_better: bool = True) -> list[float]:
            min_v, max_v = min(values), max(values)
            if max_v == min_v:
                return [50.0] * len(values)
            if higher_better:
                return [100 * (v - min_v) / (max_v - min_v) for v in values]
            return [100 * (max_v - v) / (max_v - min_v) for v in values]

        # 逐项标准化为 0-100
        keys = ["momentum", "acceleration", "turnover_ratio", "amount_ratio", "industry_score", "signal_bonus"]
        for key in keys:
            values = [c[key] for c in candidates]
            for c, v in zip(candidates, _normalize(values, higher_better=True)):
                c[f"{key}_score"] = v

        # 突破位：最佳区间 [0.7, 0.95]，已过前高或仍在底部扣分
        position_scores = []
        for c in candidates:
            p = c["position"]
            if 0.7 <= p <= 0.95:
                position_scores.append(100.0)
            elif p < 0.7:
                position_scores.append(100 * p / 0.7)
            else:
                position_scores.append(max(0.0, 100 * (1 - p) / 0.05))
        for c, v in zip(candidates, position_scores):
            c["position_score"] = v

        # 波动质量：目标 3% 左右
        volatility_scores = []
        for c in candidates:
            v = c["volatility"]
            volatility_scores.append(max(0.0, 100 - abs(v - 3.0) * 20))
        for c, v in zip(candidates, volatility_scores):
            c["volatility_score"] = v

        # 向上空间越大越好
        for c, v in zip(candidates, _normalize([c["upside_range"] for c in candidates])):
            c["upside_range_score"] = v

        # 加权总分
        factor_weights = {
            "momentum": 0.25,
            "acceleration": 0.15,
            "turnover_ratio": 0.15,
            "amount_ratio": 0.10,
            "position": 0.10,
            "industry_score": 0.10,
            "signal_bonus": 0.05,
            "volatility": 0.05,
            "upside_range": 0.05,
        }
        for c in candidates:
            c["total_score"] = round(
                factor_weights["momentum"] * c["momentum_score"]
                + factor_weights["acceleration"] * c["acceleration_score"]
                + factor_weights["turnover_ratio"] * c["turnover_ratio_score"]
                + factor_weights["amount_ratio"] * c["amount_ratio_score"]
                + factor_weights["position"] * c["position_score"]
                + factor_weights["industry_score"] * c["industry_score"]
                + factor_weights["signal_bonus"] * c["signal_bonus_score"]
                + factor_weights["volatility"] * c["volatility_score"]
                + factor_weights["upside_range"] * c["upside_range_score"],
                2,
            )

        candidates.sort(key=lambda x: x["total_score"], reverse=True)
        top = candidates[:top_n]

        # 生成选中理由
        for c in top:
            reasons = []
            if c["momentum_score"] >= 80:
                reasons.append("动量强劲")
            if c["acceleration_score"] >= 80:
                reasons.append("加速上攻")
            if c["turnover_ratio_score"] >= 80 or c["amount_ratio_score"] >= 80:
                reasons.append("量能突增")
            if c["position_score"] >= 80:
                reasons.append("突破区间")
            if c["industry_score"] >= 80:
                reasons.append("行业东风")
            if c["signal_bonus_score"] > 0:
                reasons.append("强势信号")
            if c["upside_range_score"] >= 80:
                reasons.append("空间较大")
            if not reasons:
                reasons.append("综合评分领先")
            c["rationale"] = "、".join(reasons[:3])

        items = [
            {
                "rank": i + 1,
                "code": c["code"],
                "name": c["name"],
                "industry": c["industry"],
                "price": round(c["price"], 2),
                "pct_change": round(c["pct_change"], 2),
                "total_score": c["total_score"],
                "upside_range": round(c["upside_range"], 2),
                "turnover_rate": round(c["turnover_rate"], 2),
                "rationale": c["rationale"],
                "factor_breakdown": {
                    "momentum": round(c["momentum_score"], 1),
                    "acceleration": round(c["acceleration_score"], 1),
                    "turnover": round(c["turnover_ratio_score"], 1),
                    "amount": round(c["amount_ratio_score"], 1),
                    "position": round(c["position_score"], 1),
                    "industry": round(c["industry_score"], 1),
                    "signal": round(c["signal_bonus_score"], 1),
                    "volatility": round(c["volatility_score"], 1),
                    "upside": round(c["upside_range_score"], 1),
                },
            }
            for i, c in enumerate(top)
        ]

        return {
            "meta": {
                "status": "ready",
                "trade_date": trade_date,
                "window": window,
                "candidate_count": len(candidates),
                "model": "multi_factor_momentum_breakout",
            },
            "summary": (
                f"基于近 {window} 日量价数据，从 {len(candidates)} 只主板股票中"
                f"选出 {len(items)} 只上涨概率与向上空间综合评分最高的标的。"
            ),
            "items": items,
        }


def micro_cap_insight(
    window: int = 20,
    threshold_billion: float = 50.0,
    top_n: int = 10,
) -> dict[str, Any]:
    """微盘股监控模块：识别市值偏小、流动性较低、波动活跃的标的。

    微盘股定义：
    - 默认取总市值排名后 20%（即小市值/微盘股区间）；
    - 用户可通过 threshold_billion 设置上限（亿 RMB），取二者较小者；
    - 若行情源未返回市值，则用低价 + 低成交额做代理。

    典型标的选取：
    - 小市值因子（市值越小越符合微盘主题）
    - 动量因子（涨幅/跌幅）
    - 换手因子（活跃度）
    - 量能异动因子（今日成交额相对近 10 日均值放大）
    - 波动因子（振幅）

    最终按类别抽取 10 只代表：强势股、高换手、量能异动、高波动、综合活跃。
    """
    window = max(10, min(60, window))
    top_n = max(5, min(30, top_n))
    threshold_billion = max(1.0, threshold_billion)

    with connection() as conn:
        dates = _recent_trade_dates(conn, window)
        if not dates:
            return {
                "meta": {"status": "waiting", "message": "尚无行情数据。"},
                "summary": "",
                "group": None,
                "items": [],
            }
        trade_date = dates[-1]

        latest_rows = conn.execute(
            """
            SELECT code, name, industry, price, pct_change, turnover_rate, amount, amplitude,
                   total_cap, circulating_cap
            FROM market_observations
            WHERE trade_date = ?
            """,
            (trade_date,),
        ).fetchall()
        if not latest_rows:
            return {
                "meta": {"status": "waiting", "message": "最新日期无数据。"},
                "summary": "",
                "group": None,
                "items": [],
            }

        placeholders = ",".join("?" for _ in dates)
        recent_rows = conn.execute(
            f"""
            SELECT code, trade_date, amount, turnover_rate, pct_change
            FROM market_observations
            WHERE trade_date IN ({placeholders})
            ORDER BY code, trade_date
            """,
            dates,
        ).fetchall()
        series_by_code: dict[str, list[dict[str, Any]]] = {}
        for row in recent_rows:
            series_by_code.setdefault(row["code"], []).append(dict(row))

        cap_values = [r["total_cap"] for r in latest_rows if r["total_cap"] is not None]
        cap_threshold: float | None = None
        if cap_values:
            # 微盘股：取固定阈值与后 20% 市值二者较小者，确保样本真正偏小
            cap_threshold = min(threshold_billion, sorted(cap_values)[int(len(cap_values) * 0.2)])

        micro_items: list[dict[str, Any]] = []
        for row in latest_rows:
            code = row["code"]
            series = series_by_code.get(code, [])
            amount_recent = series[-10:] if len(series) >= 10 else series
            amount_avg = sum((r["amount"] or 0) for r in amount_recent) / max(1, len(amount_recent))
            price = row["price"] or 0.0
            total_cap = row["total_cap"]

            is_micro = False
            if cap_threshold is not None and total_cap is not None:
                is_micro = total_cap <= cap_threshold
            elif cap_threshold is not None:
                # 部分缺失市值时，用低价 + 低成交额兜底
                is_micro = price < 15 or amount_avg < 50_000_000
            else:
                is_micro = price < 15 or amount_avg < 50_000_000

            if not is_micro:
                continue

            micro_items.append(
                {
                    "code": code,
                    "name": row["name"],
                    "industry": row["industry"] or "未分类",
                    "price": price,
                    "pct_change": row["pct_change"] or 0.0,
                    "turnover_rate": row["turnover_rate"] or 0.0,
                    "amount": row["amount"] or 0.0,
                    "amplitude": row["amplitude"] or 0.0,
                    "total_cap": total_cap,
                    "circulating_cap": row["circulating_cap"],
                    "amount_avg": amount_avg,
                }
            )

        if not micro_items:
            return {
                "meta": {
                    "status": "ready",
                    "trade_date": trade_date,
                    "window": window,
                    "threshold_billion": threshold_billion,
                    "universe_count": len(latest_rows),
                },
                "summary": "当前未识别出微盘股样本。",
                "group": None,
                "items": [],
            }

        group = {
            "stock_count": len(micro_items),
            "avg_pct_change": round(sum(i["pct_change"] for i in micro_items) / len(micro_items), 3),
            "limit_up_count": sum(1 for i in micro_items if i["pct_change"] >= 9.5),
            "gainer_count": sum(1 for i in micro_items if i["pct_change"] > 5),
            "loser_count": sum(1 for i in micro_items if i["pct_change"] < -5),
            "avg_turnover": round(sum(i["turnover_rate"] for i in micro_items) / len(micro_items), 3),
            "total_amount_billion": round(sum(i["amount"] for i in micro_items) / 100_000_000, 3),
            "max_pct_change": round(max(i["pct_change"] for i in micro_items), 2),
            "min_pct_change": round(min(i["pct_change"] for i in micro_items), 2),
            "cap_threshold_billion": round(cap_threshold, 2) if cap_threshold else None,
        }

        def _norm(values: list[float], higher_better: bool = True) -> list[float]:
            min_v, max_v = min(values), max(values)
            if max_v == min_v:
                return [50.0] * len(values)
            if higher_better:
                return [100 * (v - min_v) / (max_v - min_v) for v in values]
            return [100 * (max_v - v) / (max_v - min_v) for v in values]

        if cap_threshold is not None:
            cap_values_for_score = [i["total_cap"] if i["total_cap"] is not None else cap_threshold for i in micro_items]
        else:
            cap_values_for_score = [i["price"] * max(0.01, i["amount_avg"] / 50_000_000) for i in micro_items]
        cap_scores = _norm(cap_values_for_score, higher_better=False)
        momentum_scores = _norm([i["pct_change"] for i in micro_items], higher_better=True)
        turnover_scores = _norm([i["turnover_rate"] for i in micro_items], higher_better=True)
        amount_surge_scores = _norm([i["amount"] / max(1, i["amount_avg"]) for i in micro_items], higher_better=True)
        volatility_scores = _norm([i["amplitude"] for i in micro_items], higher_better=True)

        for item, cs, ms, ts, a_s, vs in zip(
            micro_items, cap_scores, momentum_scores, turnover_scores, amount_surge_scores, volatility_scores
        ):
            item["cap_score"] = cs
            item["momentum_score"] = ms
            item["turnover_score"] = ts
            item["amount_surge_score"] = a_s
            item["volatility_score"] = vs
            item["total_score"] = round(
                0.25 * cs + 0.25 * ms + 0.15 * ts + 0.15 * a_s + 0.15 * vs + 0.05 * (100 - abs(ms - 50)),
                2,
            )

        # 按类别选典型，避免重复，确保覆盖多种微盘特征
        used: set[str] = set()
        selected: list[dict[str, Any]] = []
        category_configs = [
            ("momentum_score", "强势微盘股", True),
            ("turnover_score", "高换手微盘股", True),
            ("amount_surge_score", "量能异动微盘股", True),
            ("volatility_score", "高波动微盘股", True),
            ("cap_score", "小市值微盘股", True),
        ]
        for key, label, reverse in category_configs:
            for item in sorted(micro_items, key=lambda x: x[key], reverse=reverse):
                if item["code"] not in used:
                    item["category"] = label
                    selected.append(item)
                    used.add(item["code"])
                    break

        # 剩余用综合分补齐
        for item in sorted(micro_items, key=lambda x: x["total_score"], reverse=True):
            if len(selected) >= top_n:
                break
            if item["code"] not in used:
                item["category"] = "综合活跃微盘股"
                selected.append(item)
                used.add(item["code"])

        selected.sort(key=lambda x: x["total_score"], reverse=True)

        items = [
            {
                "rank": idx + 1,
                "code": i["code"],
                "name": i["name"],
                "industry": i["industry"],
                "price": round(i["price"], 2),
                "pct_change": round(i["pct_change"], 2),
                "turnover_rate": round(i["turnover_rate"], 2),
                "amount_billion": round(i["amount"] / 100_000_000, 2),
                "amplitude": round(i["amplitude"], 2),
                "total_cap_billion": round(i["total_cap"], 2) if i["total_cap"] is not None else None,
                "total_score": i["total_score"],
                "category": i["category"],
            }
            for idx, i in enumerate(selected[:top_n])
        ]

        summary = (
            f"当前识别出 {group['stock_count']} 只微盘股"
            f"（总市值阈值约 {group['cap_threshold_billion'] or '—'} 亿），"
            f"平均涨幅 {group['avg_pct_change']:+.2f}%，涨停 {group['limit_up_count']} 家，"
            f"涨超 5% {group['gainer_count']} 家；选出 {len(items)} 只典型标的。"
        )

        return {
            "meta": {
                "status": "ready",
                "trade_date": trade_date,
                "window": window,
                "threshold_billion": threshold_billion,
                "universe_count": len(latest_rows),
            },
            "summary": summary,
            "group": group,
            "items": items,
        }


# 换手达到该水平时，整段流通市值记为完全活跃。
_ACTIVE_BENCHMARK = 3.0
_MIN_ACTIVE_UNIVERSE = 1000
_CAP_BANDS: tuple[tuple[str, float, float, str], ...] = (
    ("微盘", 0.0, 50.0, "<50亿"),
    ("小盘", 50.0, 150.0, "50–150亿"),
    ("中盘", 150.0, 500.0, "150–500亿"),
    ("大盘", 500.0, float("inf"), "≥500亿"),
)


def _clip(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _fmt_cap(billion: float) -> str:
    if abs(billion) >= 10000:
        return f"{billion / 10000:.2f} 万亿"
    return f"{billion:.0f} 亿"


def _float_cap_billion(
    circulating_cap: float | None,
    total_cap: float | None,
    amount: float | None,
    turnover_rate: float | None,
) -> float | None:
    """流通市值（亿元）。优先用行情源流通市值，缺失时用成交额/换手率回推。"""
    if circulating_cap is not None and circulating_cap > 0:
        return float(circulating_cap)
    if turnover_rate and amount and turnover_rate > 0.05 and amount > 0:
        return (float(amount) / 100_000_000) / (float(turnover_rate) / 100.0)
    if total_cap is not None and total_cap > 0:
        return float(total_cap)
    return None


def _band_of(cap: float) -> str:
    for name, low, high, _label in _CAP_BANDS:
        if low <= cap < high:
            return name
    return "大盘"


def _norm_scores(values: list[float]) -> list[float]:
    if not values:
        return []
    lo, hi = min(values), max(values)
    if hi == lo:
        return [50.0] * len(values)
    return [100.0 * (v - lo) / (hi - lo) for v in values]


def _empty_active_cap(message: str) -> dict[str, Any]:
    return {
        "meta": {
            "status": "waiting",
            "message": message,
            "benchmark_turnover": _ACTIVE_BENCHMARK,
        },
        "summary": "",
        "snapshot": None,
        "bands": [],
        "industries": [],
        "history": [],
        "items": [],
    }


def _day_active_metrics(day_rows: list[sqlite3.Row]) -> dict[str, float]:
    float_cap = 0.0
    active_cap = 0.0
    full_cap = 0.0
    active_amount = 0.0
    full_count = 0
    turnovers: list[float] = []
    for row in day_rows:
        cap = _float_cap_billion(
            row["circulating_cap"], row["total_cap"], row["amount"], row["turnover_rate"]
        )
        if cap is None:
            continue
        turnover = float(row["turnover_rate"] or 0.0)
        intensity = _clip(turnover / _ACTIVE_BENCHMARK, 0.0, 1.0)
        float_cap += cap
        active_cap += cap * intensity
        turnovers.append(turnover)
        if turnover >= _ACTIVE_BENCHMARK:
            full_cap += cap
            full_count += 1
            active_amount += float(row["amount"] or 0.0)
    return {
        "float_cap": float_cap,
        "active_cap": active_cap,
        "full_cap": full_cap,
        "full_count": float(full_count),
        "active_amount": active_amount / 100_000_000,
        "avg_turnover": mean(turnovers) if turnovers else 0.0,
        "ratio": (active_cap / float_cap * 100.0) if float_cap else 0.0,
    }


def active_cap_insight(window: int = 20, top_n: int = 10) -> dict[str, Any]:
    """活跃市值监控。

    个股活跃市值 = 流通市值 × min(1, 当日换手率 / 3%)。
    市场活跃市值是个股活跃市值之和，用来看有多少流通盘真正在交易，
    以及这笔活钱落在哪个市值带、哪个行业。
    """
    window = max(5, min(60, window))
    top_n = max(5, min(20, top_n))

    with connection() as conn:
        dates = _recent_trade_dates(conn, window)
        if not dates:
            return _empty_active_cap("尚无行情数据。")
        placeholders = ",".join("?" for _ in dates)
        rows = conn.execute(
            f"""
            SELECT trade_date, code, name, industry, price, pct_change,
                   turnover_rate, amount, total_cap, circulating_cap, captured_at
            FROM market_observations
            WHERE trade_date IN ({placeholders})
            """,
            dates,
        ).fetchall()

    by_date: dict[str, list[sqlite3.Row]] = {}
    for row in rows:
        by_date.setdefault(row["trade_date"], []).append(row)
    eligible = [day for day in dates if len(by_date.get(day, [])) >= _MIN_ACTIVE_UNIVERSE]
    if not eligible:
        return _empty_active_cap("有效横截面不足，暂无法计算活跃市值。")

    history: list[dict[str, Any]] = []
    metrics_by_date: dict[str, dict[str, float]] = {}
    for trade_date in eligible:
        metrics = _day_active_metrics(by_date[trade_date])
        metrics_by_date[trade_date] = metrics
        history.append(
            {
                "trade_date": trade_date,
                "float_cap_billion": round(metrics["float_cap"], 1),
                "active_cap_billion": round(metrics["active_cap"], 1),
                "active_ratio": round(metrics["ratio"], 2),
                "active_count": int(metrics["full_count"]),
            }
        )

    trade_date = eligible[-1]
    current = metrics_by_date[trade_date]
    prior = metrics_by_date[eligible[-2]] if len(eligible) >= 2 else None
    captured_values = [row["captured_at"] for row in by_date[trade_date] if row["captured_at"]]
    captured_at = max(captured_values) if captured_values else None
    intraday = False
    if isinstance(captured_at, str) and len(captured_at) >= 13:
        try:
            intraday = int(captured_at[11:13]) < 15
        except ValueError:
            intraday = False

    prior_turnovers: dict[str, list[float]] = {}
    for day in eligible[:-1]:
        for row in by_date[day]:
            turnover = row["turnover_rate"]
            if turnover is not None and turnover > 0:
                prior_turnovers.setdefault(row["code"], []).append(float(turnover))

    stocks: list[dict[str, Any]] = []
    for row in by_date[trade_date]:
        cap = _float_cap_billion(
            row["circulating_cap"], row["total_cap"], row["amount"], row["turnover_rate"]
        )
        if cap is None or cap <= 0:
            continue
        turnover = float(row["turnover_rate"] or 0.0)
        intensity = _clip(turnover / _ACTIVE_BENCHMARK, 0.0, 1.0)
        own = prior_turnovers.get(row["code"], [])
        base = median(own) if len(own) >= 3 else None
        surge = (turnover / base) if base and base > 0 else None
        name = str(row["name"] or "")
        stocks.append(
            {
                "code": row["code"],
                "name": name,
                "industry": row["industry"] or "未分类",
                "price": float(row["price"] or 0.0),
                "pct_change": float(row["pct_change"] or 0.0),
                "turnover_rate": turnover,
                "amount": float(row["amount"] or 0.0),
                "float_cap": cap,
                "active_cap": cap * intensity,
                "intensity": intensity,
                "surge": surge,
                "band": _band_of(cap),
                "st": "ST" in name.upper(),
            }
        )

    bands: list[dict[str, Any]] = []
    for name, _low, _high, label in _CAP_BANDS:
        members = [item for item in stocks if item["band"] == name]
        float_sum = sum(item["float_cap"] for item in members)
        active_sum = sum(item["active_cap"] for item in members)
        bands.append(
            {
                "band": name,
                "range_label": label,
                "stock_count": len(members),
                "active_count": sum(1 for item in members if item["turnover_rate"] >= _ACTIVE_BENCHMARK),
                "float_cap_billion": round(float_sum, 1),
                "active_cap_billion": round(active_sum, 1),
                "active_ratio": round(active_sum / float_sum * 100, 2) if float_sum else 0.0,
                "avg_pct_change": round(mean(item["pct_change"] for item in members), 2) if members else 0.0,
                "avg_turnover": round(mean(item["turnover_rate"] for item in members), 2) if members else 0.0,
                "amount_billion": round(sum(item["amount"] for item in members) / 100_000_000, 2),
            }
        )

    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in stocks:
        grouped.setdefault(item["industry"], []).append(item)
    industries: list[dict[str, Any]] = []
    for industry, members in grouped.items():
        float_sum = sum(item["float_cap"] for item in members)
        active_sum = sum(item["active_cap"] for item in members)
        if active_sum <= 0:
            continue
        industries.append(
            {
                "industry": industry,
                "stock_count": len(members),
                "active_count": sum(1 for item in members if item["turnover_rate"] >= _ACTIVE_BENCHMARK),
                "active_cap_billion": round(active_sum, 2),
                "active_ratio": round(active_sum / float_sum * 100, 2) if float_sum else 0.0,
                "avg_pct_change": round(mean(item["pct_change"] for item in members), 2),
                "amount_billion": round(sum(item["amount"] for item in members) / 100_000_000, 2),
            }
        )
    industries.sort(key=lambda item: item["active_cap_billion"], reverse=True)
    industries = industries[:8]

    pool = [item for item in stocks if item["turnover_rate"] >= 1.0 and item["float_cap"] >= 8]
    if len(pool) < top_n:
        pool = [item for item in stocks if item["turnover_rate"] >= 0.5 and item["float_cap"] >= 5]
    part_scores = _norm_scores([item["active_cap"] for item in pool])
    surge_scores = _norm_scores([_clip(item["surge"] if item["surge"] is not None else 1.0, 0.0, 8.0) for item in pool])
    for item, part_score, surge_score in zip(pool, part_scores, surge_scores):
        momentum = _clip((item["pct_change"] + 8.0) / 16.0, 0.0, 1.0) * 100.0
        raw = 0.40 * part_score + 0.25 * item["intensity"] * 100.0 + 0.20 * surge_score + 0.15 * momentum
        if item["st"]:
            raw *= 0.7
        item["total_score"] = round(raw, 2)

    used: set[str] = set()
    selected: list[dict[str, Any]] = []

    def take(predicate: Any, category: str, key: Any, reverse: bool = True) -> None:
        ranked = sorted(
            (item for item in pool if item["code"] not in used and predicate(item)),
            key=key,
            reverse=reverse,
        )
        if not ranked:
            return
        chosen = ranked[0]
        chosen["category"] = category
        selected.append(chosen)
        used.add(chosen["code"])

    take(lambda item: item["intensity"] >= 0.67, "活跃市值核心", lambda item: item["active_cap"])
    take(
        lambda item: item["surge"] is not None and item["turnover_rate"] >= 2,
        "换手跃升",
        lambda item: item["surge"] or 0,
    )
    for band, category in (("微盘", "微盘活跃"), ("小盘", "小盘活跃"), ("中盘", "中盘活跃"), ("大盘", "大盘活跃")):
        take(
            lambda item, name=band: item["band"] == name and item["turnover_rate"] >= 2,
            category,
            lambda item: item["active_cap"],
        )
        if not any(item["category"] == category for item in selected):
            take(lambda item, name=band: item["band"] == name, category, lambda item: item["active_cap"])
    take(
        lambda item: item["turnover_rate"] >= 4 and item["pct_change"] <= -3,
        "放量流出",
        lambda item: item["pct_change"],
        reverse=False,
    )
    for item in sorted(pool, key=lambda row: row["total_score"], reverse=True):
        if len(selected) >= top_n:
            break
        if item["code"] in used:
            continue
        item["category"] = "综合活跃"
        selected.append(item)
        used.add(item["code"])

    selected.sort(key=lambda item: item["total_score"], reverse=True)
    items = [
        {
            "rank": index + 1,
            "code": item["code"],
            "name": item["name"],
            "industry": item["industry"],
            "band": item["band"],
            "price": round(item["price"], 2),
            "pct_change": round(item["pct_change"], 2),
            "turnover_rate": round(item["turnover_rate"], 2),
            "float_cap_billion": round(item["float_cap"], 2),
            "active_cap_billion": round(item["active_cap"], 2),
            "intensity": round(item["intensity"] * 100, 1),
            "surge": round(item["surge"], 2) if item["surge"] is not None else None,
            "total_score": item["total_score"],
            "category": item["category"],
        }
        for index, item in enumerate(selected[:top_n])
    ]

    delta = None if prior is None else current["active_cap"] - prior["active_cap"]
    ratio_delta = None if prior is None else current["ratio"] - prior["ratio"]
    lead = max(bands, key=lambda band: band["active_cap_billion"])
    hottest = max(bands, key=lambda band: band["active_ratio"])
    lead_share = (
        lead["active_cap_billion"] / current["active_cap"] * 100 if current["active_cap"] else 0.0
    )
    if lead["band"] == hottest["band"]:
        band_text = (
            f"活钱主要在{lead['band']}（{lead['range_label']}，占活跃市值 {lead_share:.0f}%，"
            f"带内活跃占比 {lead['active_ratio']:.0f}%）。"
        )
    else:
        band_text = (
            f"活跃市值规模最大的是{lead['band']}（占 {lead_share:.0f}%），"
            f"活跃程度最高的是{hottest['band']}（带内活跃占比 {hottest['active_ratio']:.0f}%）。"
        )
    delta_text = f"，较上一交易日 {delta:+.0f} 亿" if delta is not None and not intraday else ""
    session_text = "当前为盘中快照，成交还在累积，活跃市值会继续抬升。" if intraday else ""
    summary = (
        f"活跃市值 = 流通市值 × min(1, 换手率/3%)。"
        f"今日 {_fmt_cap(current['active_cap'])}，占流通市值 {current['ratio']:.1f}%"
        f"{delta_text}；换手达到 3% 的完全活跃股票 {int(current['full_count'])} 家。"
        f"{band_text}{session_text}选出 {len(items)} 只典型标的。"
    )

    return {
        "meta": {
            "status": "ready",
            "trade_date": trade_date,
            "window": window,
            "benchmark_turnover": _ACTIVE_BENCHMARK,
            "universe_count": len(by_date[trade_date]),
            "intraday": intraday,
            "captured_at": captured_at,
            "model": "float_cap_times_turnover_intensity",
        },
        "summary": summary,
        "snapshot": {
            "float_cap_billion": round(current["float_cap"], 1),
            "active_cap_billion": round(current["active_cap"], 1),
            "full_active_cap_billion": round(current["full_cap"], 1),
            "active_ratio": round(current["ratio"], 2),
            "active_count": int(current["full_count"]),
            "active_amount_billion": round(current["active_amount"], 2),
            "avg_turnover": round(current["avg_turnover"], 2),
            "prior_active_cap_billion": None if prior is None else round(prior["active_cap"], 1),
            "active_cap_delta_billion": None if delta is None else round(delta, 1),
            "active_ratio_delta": None if ratio_delta is None else round(ratio_delta, 2),
        },
        "bands": bands,
        "industries": industries,
        "history": history,
        "items": items,
    }
