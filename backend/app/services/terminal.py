"""Market phase, intraday leaders and next-open simulation."""

import os
from collections import defaultdict
from datetime import date
from math import floor, isfinite
from pathlib import Path
from statistics import mean

from app.errors import ServiceError
from app.storage.database import connection
from app.storage.queries import query

VERSION = (Path(__file__).parents[1] / "VERSION").read_text().strip()


def version():
    return dict(version=VERSION, revision=os.getenv("BUILD_REVISION", "local"))


def symbols():
    with connection() as c:
        return query(
            c,
            """SELECT code,name,industry FROM market_observations
            WHERE trade_date=(SELECT max(trade_date) FROM market_observations)
            ORDER BY code""",
        )


def phase(score, delta):
    if score < 25:
        return "低迷"
    if delta <= -8:
        return "退潮"
    if score >= 75:
        return "高热"
    if delta >= 8:
        return "回暖"
    return "偏强" if score >= 55 else "分歧"


def leadership(rows):
    groups = defaultdict(dict)
    for r in rows:
        if r["industry"] in (None, "", "-", "未知", "未分类") or r["move"] <= 0:
            continue
        item = groups[r["industry"]].setdefault(
            r["code"],
            dict(
                code=r["code"],
                name=r["name"],
                industry=r["industry"],
                first=r["m"],
                last=r["m"],
                periods=set(),
                moments=set(),
                peak=0,
            ),
        )
        item["last"] = r["m"]
        item["periods"].add(r["w"])
        item["moments"].add(r["m"])
        item["peak"] = max(item["peak"], r["multiple"])
    output = []
    for group in groups.values():
        if len(group) < 2:
            continue
        for item in group.values():
            first = item["first"]
            end = min(first + 10, 690 if first <= 690 else 900)
            following = sum(first < x["first"] <= end for x in group.values())
            earlier = sum(x["first"] < first for x in group.values())
            times = len(item.pop("moments"))
            item["periods"] = sorted(item["periods"])
            parts = [
                round(25 * (1 - earlier / (len(group) - 1)), 1),
                min(30, following * 6),
                4 * len(item["periods"]),
                min(15, times * 3),
                min(10, item["peak"]),
            ]
            output.append(
                dict(**item, times=times, following=following, parts=parts, score=round(sum(parts), 1))
            )
    return sorted(output, key=lambda x: (-x["score"], x["first"], x["code"]))[:30]


def cycle():
    with connection() as c:
        trend = query(
            c,
            """SELECT day,m,score,breadth,strong,total FROM mood
            WHERE (day,m) IN (SELECT day,max(m) FROM mood GROUP BY day
                ORDER BY day DESC LIMIT 30) ORDER BY day""",
        )
        for i, point in enumerate(trend):
            prior = [r["score"] for r in trend[max(0, i - 5) : i]]
            delta = round(point["score"] - mean(prior), 1) if prior else None
            point.update(delta=delta, phase=phase(point["score"], delta) if i >= 3 else "积累中")
        rows = (
            query(
                c,
                """SELECT industry,code,name,m,w,move,multiple FROM pulse_log
                     WHERE day=? AND move>0 ORDER BY m""",
                trend[-1]["day"],
            )
            if trend
            else []
        )
    return dict(trend=trend, leaders=leadership(rows))


def simulate(rows, start, end, fast, slow, capital, cost, slip, strategy):
    cash, shares, basis = float(capital), 0, 0
    high, drawdown = cash, 0
    curve, trades, closed = [], [], []
    skipped = 0
    closes = [r["close"] for r in rows]
    fee, impact = cost / 10000, slip / 10000
    for i in range(slow + 1, len(rows)):
        r = rows[i]
        if not start <= r["day"] <= end:
            continue
        last = closes[i - 1]
        short = mean(closes[i - fast : i])
        if strategy == "ma":
            want = short > mean(closes[i - slow : i])
        else:
            want = last >= short if shares else last > max(closes[i - slow - 1 : i - 1])
        price = r["open"]
        if not curve:
            benchmark = price
        if want != bool(shares):
            locked = r["high"] == r["low"] and (price > last if want else price < last)
            fill = price * (1 + impact if want else 1 - impact)
            qty = floor(cash / (fill * (1 + fee) * 100)) * 100 if want else shares
            if locked or not qty:
                skipped += 1
            else:
                amount = fill * qty
                if want:
                    basis = amount * (1 + fee)
                    cash -= basis
                    shares = qty
                else:
                    proceeds = amount * (1 - fee)
                    closed.append(proceeds - basis)
                    cash += proceeds
                    shares = 0
                trades.append(
                    dict(
                        day=r["day"],
                        signal=rows[i - 1]["day"],
                        side="买入" if want else "卖出",
                        price=round(fill, 4),
                        qty=qty,
                        fee=round(amount * fee, 2),
                        pnl=None if want else round(closed[-1], 2),
                    )
                )
        equity = cash + shares * r["close"]
        high = max(high, equity)
        drawdown = min(drawdown, 100 * (equity / high - 1))
        curve.append(
            dict(
                day=r["day"],
                equity=round(equity, 2),
                ret=round(100 * (equity / capital - 1), 2),
                benchmark=round(100 * (r["close"] / benchmark - 1), 2),
            )
        )
    if not curve:
        raise ServiceError(422, "缺少有效日线或预热样本，请补齐历史或缩短慢周期")
    return dict(
        curve=curve,
        trades=trades,
        drawdown=round(drawdown, 2),
        holding=shares,
        skipped=skipped,
        rounds=len(closed),
        win=round(100 * sum(v > 0 for v in closed) / len(closed), 2) if closed else None,
    )


def backtest(
    code: str,
    start: date = date.min,
    end: date = date.max,
    fast: int = 5,
    slow: int = 20,
    capital: int = 100000,
    cost: float = 5,
    slip: float = 3,
    strategy: str = "ma",
):
    if fast >= slow or start > end:
        raise ServiceError(422, "快周期须小于慢周期，起始日不能晚于结束日")
    with connection() as c:
        raw = query(
            c,
            """SELECT day,open,high,low,close,volume FROM bars WHERE code=? AND day<=?
            UNION ALL SELECT trade_date,open_price,high_price,low_price,price,volume
            FROM market_observations o WHERE code=? AND trade_date<=?
            AND substr(captured_at,12,5)>='15:00'
            AND NOT EXISTS (SELECT 1 FROM bars b WHERE b.code=o.code AND b.day=o.trade_date)
            ORDER BY 1""",
            code,
            str(end),
            code,
            str(end),
        )
    rows = [
        r
        for r in raw
        if all(r[k] and isfinite(r[k]) and r[k] > 0 for k in ("open", "high", "low", "close", "volume"))
    ]
    if not rows:
        raise ServiceError(422, "没有有效日线，请到异动研究 → 数据管理补齐历史")
    return simulate(rows, str(start), str(end), fast, slow, capital, cost, slip, strategy)
