"""Minute evidence and matched observations. Only the impact study looks past a trigger."""

import json
import zlib
from collections import defaultdict
from datetime import datetime
from statistics import mean

from app.errors import ServiceError
from app.providers.eastmoney import CN_TZ
from app.services.desk import limits
from app.services.research import HORIZONS, WINDOWS
from app.storage.database import connection

UNKNOWN = (None, "", "-", "未知", "未分类")


def regime(breadth):
    if breadth is None:
        return "未知"
    return "偏强" if breadth >= 60 else "偏弱" if breadth <= 40 else "分化"


def calendar(c, today):
    return [d for (d,) in c.execute("SELECT day FROM sessions WHERE day<=? ORDER BY day", (today,))]


def prices(c, start, end, code=""):
    """Daily quotes keyed by session. A missing observation never shifts a horizon."""
    result = defaultdict(dict)
    # For a single stock only load its own prices and peers present on signal days.
    params = (start, end, start, end)
    prefix = suffix = ""
    if code:
        prefix = """WITH peers(stock) AS (
            SELECT ? UNION SELECT u.code FROM constituents u
            JOIN constituents f ON f.day=u.day AND u.industry=f.industry
            WHERE f.code=? AND u.day BETWEEN ? AND ? AND f.industry NOT IN ('','-','未知','未分类')
        ) """
        suffix = " AND code IN (SELECT stock FROM peers)"
        params = (code, code, start, end, *params)
    for day, code, op, close in c.execute(
        f"""{prefix}
        SELECT trade_date,code,open_price,price FROM market_observations
        WHERE trade_date BETWEEN ? AND ? AND volume>0 AND price>0 AND substr(captured_at,12,5)>='15:00' {suffix}
        UNION ALL
        SELECT day,code,open,close FROM bars WHERE day BETWEEN ? AND ? AND volume>0 AND close>0 {suffix}
        """,
        params,
    ):
        result[day][code] = (op, close)
    return result


def signals(c, day, w, history, daily, code=""):
    """Keep both directions. Only immutable first-hit attributes enter the cohort."""
    args = (w, day, code) if code else (w, day)
    extra = " AND p.code=?" if code else ""
    seen = {}
    sql = (
        """WITH triggers AS (
        SELECT day,w,code,move>0 AS up,min(m) AS first,max(m) AS last,count(*) AS hits
        FROM pulse_log p WHERE w=? AND day=?"""
        + extra
        + """
        GROUP BY day,w,code,move>0)
      SELECT p.*,t.last,t.hits,b.breadth,coalesce(u.prev,o.previous_close) prev
      FROM pulse_log p JOIN triggers t USING(day,w,code) LEFT JOIN mood b USING(day,m)
      LEFT JOIN constituents u ON u.day=p.day AND u.code=p.code
      LEFT JOIN market_observations o ON o.trade_date=p.day AND o.code=p.code
      WHERE p.m=t.first ORDER BY p.m,p.code"""
    )
    for row in c.execute(sql, args):
        stock, up = row["code"], row["move"] > 0
        key = stock, up
        prev = row["prev"]
        pct = round(100 * (row["price"] / prev - 1), 2) if prev and prev > 0 else None
        closes = [daily[d][stock][1] for d in history if stock in daily[d]]
        pos = None
        if len(closes) >= 15 and max(closes) > min(closes):
            pos = round(100 * (row["price"] - min(closes)) / (max(closes) - min(closes)), 1)
        early = up and pct is not None and -2 <= pct < 4
        seen[key] = dict(
            code=stock,
            name=row["name"],
            industry=row["industry"],
            m=row["m"],
            price=row["price"],
            up=up,
            move=row["move"],
            multiple=row["multiple"],
            net=row["net"],
            n=row["n"],
            regime=regime(row["breadth"]),
            pct=pct,
            pos=pos,
            early=early,
            low=early and pos is not None and pos <= 35,
            high=not up and pos is not None and pos >= 80,
            hits=row["hits"],
            last=row["last"],
        )
    return list(seen.values())


def _frame(c, day, m):
    row = c.execute("SELECT data FROM archive WHERE day=? AND m=?", (day, m)).fetchone()
    return json.loads(zlib.decompress(row[0])) if row else {}


def flows(c, day, m, w, last=None):
    """Use the same endpoints for every stock. Stored speeds enforce continuity."""
    if m - w < (780 if m >= 780 else 570):
        return [], 0, 0
    first = _frame(c, day, m - w)
    if last is None:
        last = _frame(c, day, m)
    groups = defaultdict(list)
    covered = eligible = 0
    for code, sector in c.execute("SELECT code,industry FROM market_observations WHERE trade_date=?", (day,)):
        a, b = first.get(code), last.get(code)
        if not a or not b or a[4] != b[4] or b[5 + WINDOWS.index(w)] is None:
            continue
        eligible += 1
        change = None if a[3] is None or b[3] is None else b[3] - a[3]
        covered += change is not None
        if sector not in UNKNOWN:
            groups[sector].append(change)
    rows = []
    for sector, values in groups.items():
        valid = [x for x in values if x is not None]
        if len(valid) >= 3 and len(valid) * 2 >= len(values):
            rows.append(
                dict(
                    industry=sector,
                    net=sum(valid),
                    covered=len(valid),
                    total=len(values),
                    positive=sum(v > 0 for v in valid),
                )
            )
    return sorted(rows, key=lambda x: abs(x["net"]), reverse=True)[:4], covered, eligible


def brief(c):
    latest = c.execute("SELECT * FROM mood ORDER BY day DESC,m DESC LIMIT 1").fetchone()
    if not latest:
        return {"day": None}
    day, m = latest["day"], latest["m"]
    days = calendar(c, day)
    history = days[-21:-1] if days and days[-1] == day else []
    daily = prices(c, history[0], history[-1]) if history else {}
    rows = signals(c, day, 5, history, daily)
    current = _frame(c, day, m)
    stars = {x for (x,) in c.execute("SELECT code FROM favorites")}
    sectors = defaultdict(lambda: [0, 0])
    start = max(780 if m >= 780 else 570, m - 14)
    for row in rows:
        row["current"] = current[row["code"]][1] if row["code"] in current else None
        row["watch"] = row["code"] in stars
        row["active"] = row["last"] >= start
        if row["active"] and row["industry"] not in UNKNOWN:
            sectors[row["industry"]][int(not row["up"])] += 1

    def picks(items):
        return sorted(items, key=lambda r: (r["watch"], r["active"], r["last"], r["multiple"]), reverse=True)[
            :5
        ]

    early = [x for x in rows if x["early"]]
    low = [x for x in early if x["low"]]
    risk = [x for x in rows if not x["up"] and (x["high"] or x["watch"] or x["active"])]
    flow, covered, total = flows(c, day, m, 5, current)
    session_open = 780 if m >= 780 else 570
    last = (
        c.execute(
            "SELECT breadth FROM mood WHERE day=? AND m=? AND source=?", (day, m - 15, latest["source"])
        ).fetchone()
        if m - 15 >= session_open
        else None
    )
    breadth = latest["breadth"]
    return dict(
        day=day,
        m=m,
        breadth=breadth,
        total=latest["total"],
        regime=regime(breadth),
        delta=round(breadth - last[0], 1) if last else None,
        eligible=json.loads(latest["eligible"])[2],
        source=latest["source"],
        low=picks(low),
        early=picks([x for x in early if not x["low"]]),
        risk=picks(risk),
        counts=[len(low), len(early) - len(low), len(risk)],
        flow=flow,
        covered=covered,
        comparable=total,
        unknown=sum(x["pos"] is None for x in early),
        sectors=[
            dict(industry=s, up=v[0], down=v[1])
            for s, v in sorted(sectors.items(), key=lambda kv: -sum(kv[1]))
            if max(v) >= 2
        ][:4],
    )


def get_brief():
    with connection() as c:
        c.execute("BEGIN")
        return brief(c)


def summarize(values):
    groups = defaultdict(list)
    for day, value in values:
        groups[day].append(value)
    daily = [mean(groups[d]) for d in sorted(groups)]
    n = len(daily)
    return dict(
        n=len(values),
        days=n,
        mean=round(mean(daily), 2) if n else None,
        recent=round(mean(daily[-10:]), 2) if n >= 20 else None,
        prior=round(mean(daily[-20:-10]), 2) if n >= 20 else None,
    )


def matches(row, kind):
    return {
        "up": row["up"],
        "down": not row["up"],
        "early": row["early"],
        "low": row["low"],
        "high": row["high"],
    }[kind]


def study_rows(c, day, w, code, kind, phase, history, daily):
    """For validation only the first trigger in one direction is needed.

    SQLite takes bare columns from the row with the unique minimum minute
    (the pulse primary key ensures there are no ties for one stock/window).
    """
    direction = "move>0" if kind in ("up", "early", "low") else "move<=0"
    extra = "AND code=?" if code else ""
    args = (day, w, code) if code else (day, w)
    sql = f"""WITH first AS (
        SELECT day,code,min(m) m,name,industry,price
        FROM pulse_log WHERE day=? AND w=? AND {direction} {extra} GROUP BY code
    )
    SELECT p.code,p.m,p.name,p.industry,p.price,b.breadth,coalesce(u.prev,o.previous_close)
    FROM first p LEFT JOIN mood b USING(day,m)
    LEFT JOIN constituents u ON u.day=p.day AND u.code=p.code
    LEFT JOIN market_observations o ON o.trade_date=p.day AND o.code=p.code
    ORDER BY p.m,p.code"""
    for stock, m, name, industry, price, breadth, prev in c.execute(sql, args):
        if phase and regime(breadth) != phase:
            continue
        if kind in ("early", "low") and (
            not prev or prev <= 0 or not -2 <= round(100 * (price / prev - 1), 2) < 4
        ):
            continue
        if kind in ("low", "high"):
            closes = [daily[d][stock][1] for d in history if stock in daily[d]]
            if len(closes) < 15 or max(closes) == min(closes):
                continue
            pos = round(100 * (price - min(closes)) / (max(closes) - min(closes)), 1)
            if (kind == "low" and pos > 35) or (kind == "high" and pos < 80):
                continue
        yield dict(code=stock, m=m, name=name, industry=industry)


def study(c, today, w, code, kind, phase):
    days = calendar(c, today)
    now = datetime.now(CN_TZ)
    intraday = today == now.date().isoformat() and now.hour < 15
    index = {d: i for i, d in enumerate(days)}
    stamps = [
        d
        for (d,) in c.execute(
            "SELECT DISTINCT day FROM mood WHERE day<=? ORDER BY day DESC LIMIT 60", (today,)
        )
    ]
    known = [d for d in stamps if d in index]
    end = min(len(days) - 1, index[known[0]] + max(HORIZONS)) if known else 0
    daily = prices(c, days[max(0, index[known[-1]] - 20)], days[end], code) if known else {}
    bench = {d: (op, cl) for d, op, cl in c.execute("SELECT * FROM benchmark WHERE day<=?", (today,))}
    totals = {h: dict(h=h, pending=0, missing=0, limit=0) for h in HORIZONS}
    values = {h: defaultdict(list) for h in HORIZONS}
    examples = []
    for day in known:
        i = index[day]
        rows = list(study_rows(c, day, w, code, kind, phase, days[max(0, i - 20) : i], daily))
        if not rows:
            continue
        if code:
            sectors = dict(
                c.execute(
                    """SELECT code,industry FROM constituents WHERE day=?
            AND industry=(SELECT industry FROM constituents WHERE day=? AND code=?)""",
                    (day, day, code),
                )
            )
        else:
            sectors = dict(c.execute("SELECT code,industry FROM constituents WHERE day=?", (day,)))
        for h in HORIZONS:
            result, group = totals[h], values[h]
            if i + h >= len(days) or (intraday and days[i + h] == today):
                result["pending"] += len(rows)
                continue
            entry, target = days[i + 1], days[i + h]
            opened, closed = daily[entry], daily[target]
            market = None
            if entry in bench and target in bench and bench[entry][0] > 0:
                market = 100 * (bench[target][1] / bench[entry][0] - 1)
            moves = {}
            averages = defaultdict(lambda: [0, 0])
            for stock, sector in sectors.items():
                op = opened.get(stock, (None,))[0]
                if sector in UNKNOWN or not op or op <= 0 or stock not in closed:
                    continue
                moves[stock] = 100 * (closed[stock][1] / op - 1)
                averages[sector][0] += moves[stock]
                averages[sector][1] += 1
            for row in rows:
                stock = row["code"]
                op = opened.get(stock, (None,))[0]
                if not op or op <= 0 or stock not in daily[day] or stock not in closed:
                    result["missing"] += 1
                    continue
                if abs(100 * (op / daily[day][stock][1] - 1)) >= limits(row["name"]) - 1e-6:
                    result["limit"] += 1
                    continue
                ret = 100 * (closed[stock][1] / op - 1)
                group["raw"].append((day, ret))
                group["positive"].append((day, 100 * int(ret > 0)))
                path = [daily[d][stock][1] for d in days[i + 1 : i + h + 1] if stock in daily[d]]
                if len(path) == h:
                    group["adverse"].append((day, min(0, 100 * (min(path) / op - 1))))
                if market is not None:
                    group["index"].append((day, ret - market))
                sector = sectors.get(stock)
                total, n = averages.get(sector, (0, 0))
                if n >= 4 and stock in moves and sector == row["industry"]:
                    group["sector"].append((day, ret - (total - moves[stock]) / (n - 1)))
                if h == 3 and len(examples) < 8:
                    examples.append(
                        dict(
                            day=day,
                            m=row["m"],
                            code=stock,
                            name=row["name"],
                            entry=entry,
                            open=op,
                            target=target,
                            close=closed[stock][1],
                            ret=round(ret, 2),
                        )
                    )
    for h, result in totals.items():
        for key in ("raw", "positive", "index", "sector", "adverse"):
            result[key] = summarize(values[h][key])
    return dict(
        sampleDays=len(stamps),
        noCalendar=len(stamps) - len(known),
        benchmark=max(bench, default=None),
        results=list(totals.values()),
        examples=examples,
    )


def get_study(w: int = 5, code: str = "", kind: str = "early", phase: str = ""):
    if w not in WINDOWS:
        raise ServiceError(422, "周期无效")
    with connection() as c:
        c.execute("BEGIN")
        return study(c, datetime.now(CN_TZ).date().isoformat(), w, code, kind, phase)


def profile(code: str, w: int = 5):
    """Within-industry order only. Exclude unfinished look-ahead windows and lunch."""
    if w not in WINDOWS:
        raise ServiceError(422, "周期无效")
    with connection() as c:
        c.execute("BEGIN")
        days = [d for (d,) in c.execute("SELECT DISTINCT day FROM mood ORDER BY day DESC LIMIT 31")][1:]
        records = []
        for day in days:
            first = c.execute(
                """SELECT m,industry,multiple FROM pulse_log
                WHERE code=? AND day=? AND w=? AND move>0 ORDER BY m LIMIT 1""",
                (code, day, w),
            ).fetchone()
            if not first:
                continue
            m, sector, multiple = first
            if sector in UNKNOWN or (m < 780 and m + 10 > 690) or m + 10 > 900:
                continue
            if (
                c.execute(
                    "SELECT count(*) FROM mood WHERE day=? AND m BETWEEN ? AND ?", (day, m, m + 10)
                ).fetchone()[0]
                != 11
            ):
                continue
            times = [
                t
                for (t,) in c.execute(
                    """SELECT min(m) FROM pulse_log WHERE day=? AND w=?
                     AND industry=? AND code<>? AND move>0 AND m<=? GROUP BY code""",
                    (day, w, sector, code, m + 10),
                )
            ]
            records.append(
                dict(
                    day=day,
                    m=m,
                    industry=sector,
                    multiple=multiple,
                    before=sum(t < m for t in times),
                    same=times.count(m),
                    after=sum(t > m for t in times),
                )
            )
        return dict(days=len(days), records=records)
