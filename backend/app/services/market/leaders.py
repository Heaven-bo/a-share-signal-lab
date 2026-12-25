from __future__ import annotations

from typing import Any

from app.services.market.insight import _industry_metrics
from app.storage.database import connection
from app.storage.market import _recent_trade_dates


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

            candidates.append(
                {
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
                }
            )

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
        keys = [
            "momentum",
            "acceleration",
            "turnover_ratio",
            "amount_ratio",
            "industry_score",
            "signal_bonus",
        ]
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
