"""Minute snapshots. Money is in yuan, price changes in percentage points."""

import csv
import logging
import math
from collections import defaultdict
from pathlib import Path
from statistics import median

from app.config import settings


def ticks(day, minute):
    """Read one completed, atomically published minute from a licensed feed."""
    hour, mins = divmod(minute, 60)
    path = Path(settings.tick_dir) / day / f"{hour:02}{mins:02}.csv"
    result = defaultdict(float)
    try:
        with path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                amount = float(row["amount"])
                if not math.isfinite(amount) or amount <= 0:
                    raise ValueError("invalid trade value")
                result[row["code"]] += {"B": 1, "S": -1}[row["side"]] * amount
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, TypeError, KeyError, csv.Error):
        logging.exception("忽略格式错误的逐笔文件 %s", path)
        return {}
    return result


def record(conn, batch):
    t = batch.captured_at
    day = t.date().isoformat()
    m = t.hour * 60 + t.minute
    if t.weekday() >= 5 or not (570 <= m <= 690 or 780 <= m <= 900):
        return
    sec = m * 60 + t.second
    conn.executemany(
        """
        INSERT INTO minutes(day,m,code,sec,pct,amount,net,source)
        VALUES(?,?,?,?,?,?,?,?)
        ON CONFLICT(day,m,code) DO UPDATE SET sec=excluded.sec,pct=excluded.pct,
          amount=excluded.amount,net=excluded.net,source=excluded.source
        WHERE excluded.sec>=minutes.sec
    """,
        (
            (day, m, q.code, sec, q.pct_change, q.amount, q.main_net, batch.source)
            for q in batch.quotes
            if q.pct_change is not None and q.amount is not None
        ),
    )
    # Jump between trading dates using the primary key, without scanning every minute.
    oldest = day
    for _ in range(settings.keep_days - 1):
        oldest = conn.execute("SELECT MAX(day) FROM minutes WHERE day<?", (oldest,)).fetchone()[0]
        if not oldest:
            return
    conn.execute("DELETE FROM minutes WHERE day<?", (oldest,))


def rank(conn, day):
    m = conn.execute("SELECT MAX(m) FROM minutes WHERE day=?", (day,)).fetchone()[0]
    empty = {"by_industry": [], "top_stocks": [], "summary": "暂无分钟数据，等待盘中采集。"}
    if m is None:
        return empty
    groups = defaultdict(list)
    start = max(m - 11, 780 if m >= 780 else 570)
    for row in conn.execute(
        """
        SELECT code,m,sec,pct,amount,net,source FROM minutes
        WHERE day=? AND m BETWEEN ? AND ? ORDER BY m
    """,
        (day, start, m),
    ):
        groups[row["code"]].append(row)
    info = {
        r["code"]: r
        for r in conn.execute("SELECT code,name,industry FROM market_observations WHERE trade_date=?", (day,))
    }
    trades = ticks(day, m - 1)
    stocks, sectors = [], defaultdict(list)
    eligible = 0
    for code, rows in groups.items():
        if code not in info or len(rows) < 5 or rows[-1]["m"] != m:
            continue
        speeds = []
        for a, b in zip(rows, rows[1:]):
            dt = b["sec"] - a["sec"]
            if (
                b["m"] != a["m"] + 1
                or not 30 <= dt <= 90
                or b["amount"] < a["amount"]
                or a["source"] != b["source"]
            ):
                speeds.clear()
                continue
            speeds.append((b["amount"] - a["amount"]) * 60 / dt)
        if len(speeds) < 4:
            continue
        baseline = median(speeds[:-1])
        if baseline <= 0:
            continue
        eligible += 1
        a, b = rows[-2:]
        multiple = speeds[-1] / baseline
        move = b["pct"] - a["pct"]
        score = min(multiple, 10) * (1 + min(abs(move), 3))
        industry = info[code]["industry"] or "未分类"
        hit = multiple >= 2 and abs(move) >= 0.2
        if industry not in ("未分类", "-", "未知"):
            sectors[industry].append(score if hit else 0)
        if not hit:
            continue
        net = None if a["net"] is None or b["net"] is None else b["net"] - a["net"]
        stocks.append(
            dict(
                code=code,
                name=info[code]["name"],
                industry=industry,
                multiple=round(multiple, 2),
                move=round(move, 3),
                score=round(score, 3),
                main_net=net,
                tick_net=trades.get(code),
            )
        )
    industries = []
    for name, scores in sectors.items():
        hits = sum(x > 0 for x in scores)
        if hits >= 2:
            industries.append(
                dict(industry=name, hits=hits, count=len(scores), score=round(sum(scores) / len(scores), 3))
            )
    stamp = f"{day} {m // 60:02}:{m % 60:02}"
    source = conn.execute("SELECT source FROM minutes WHERE day=? AND m=? LIMIT 1", (day, m)).fetchone()[0]
    stamp += " · 新浪采集时间" if source == "sina" else " · 东财报价时间"
    summary = (
        f"{stamp} · {eligible} 只有可比基线，{len(stocks)} 只异动。"
        if eligible
        else f"{stamp} · 等待连续 5 个有效分钟采样，午后重新建立基线。"
    )
    return dict(
        summary=summary,
        sample=stamp,
        by_industry=sorted(industries, key=lambda x: -x["score"])[:10],
        top_stocks=sorted(stocks, key=lambda x: -x["score"])[:15],
    )
