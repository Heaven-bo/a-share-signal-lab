from __future__ import annotations

from typing import Any

from app.storage.database import connection
from app.storage.market import _recent_trade_dates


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
            cap_values_for_score = [
                i["total_cap"] if i["total_cap"] is not None else cap_threshold for i in micro_items
            ]
        else:
            cap_values_for_score = [i["price"] * max(0.01, i["amount_avg"] / 50_000_000) for i in micro_items]
        cap_scores = _norm(cap_values_for_score, higher_better=False)
        momentum_scores = _norm([i["pct_change"] for i in micro_items], higher_better=True)
        turnover_scores = _norm([i["turnover_rate"] for i in micro_items], higher_better=True)
        amount_surge_scores = _norm(
            [i["amount"] / max(1, i["amount_avg"]) for i in micro_items], higher_better=True
        )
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
