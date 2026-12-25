from __future__ import annotations

import sqlite3
from typing import Any

from app.services.intraday import rank
from app.storage.database import connection
from app.storage.market import _recent_trade_dates, _rows_as_dicts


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
        f"强势主题集中在「{lead['industry']}」等 {len(hot)} 个行业，以涨超 5% 家数和涨停家数衡量主题热度。"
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


def _main_board_hot_stocks(
    conn: sqlite3.Connection, trade_date: str, hot_industries: list[str]
) -> dict[str, Any]:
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
    candidates = [i for i in metrics if (i["limit_up_count"] or 0) > 0 and (i["avg_pct_change"] or 0) > 1.5][
        :8
    ]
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
