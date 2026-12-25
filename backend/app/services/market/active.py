from __future__ import annotations

import sqlite3
from statistics import mean, median
from typing import Any

from app.storage.database import connection
from app.storage.market import _recent_trade_dates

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
    surge_scores = _norm_scores(
        [_clip(item["surge"] if item["surge"] is not None else 1.0, 0.0, 8.0) for item in pool]
    )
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
    for band, category in (
        ("微盘", "微盘活跃"),
        ("小盘", "小盘活跃"),
        ("中盘", "中盘活跃"),
        ("大盘", "大盘活跃"),
    ):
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
    lead_share = lead["active_cap_billion"] / current["active_cap"] * 100 if current["active_cap"] else 0.0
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
