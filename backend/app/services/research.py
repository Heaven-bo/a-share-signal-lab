"""Persist minute research independently of the rolling SQLite sample cache."""

import json
import os
import zlib
from collections import defaultdict
from statistics import median

from app.storage.database import connection
from app.storage.queries import query

WINDOWS = (1, 3, 5, 15, 30)
HORIZONS = (1, 3, 5, 10)
HOOK = os.getenv("ALERT_WEBHOOK", "").strip()


def pack(values):
    return zlib.compress(json.dumps(values, separators=(",", ":"), allow_nan=False).encode(), 2)


def snapshot(c, day, m):
    """A packed entry stores second, pct, cumulative CNY, net, source and five speeds."""
    prior = defaultdict(list)
    for row in c.execute("SELECT data FROM archive WHERE m=? AND day<? ORDER BY day DESC LIMIT 20", (m, day)):
        for code, data in json.loads(zlib.decompress(row[0])).items():
            prior[code].append(data)
    samples = defaultdict(list)
    start = max(m - 40, 780 if m >= 780 else 570)
    for r in c.execute(
        "SELECT code,m,sec,pct,amount,net,source FROM minutes WHERE day=? AND m BETWEEN ? AND ? ORDER BY m",
        (day, start, m),
    ):
        seq = samples[r[0]]
        if seq:
            a = seq[-1]
            if r[1] != a[1] + 1 or not 30 <= r[2] - a[2] <= 90 or r[4] < a[4] or r[6] != a[6]:
                seq.clear()
        seq.append(r)
    info = {
        r[0]: r
        for r in c.execute(
            "SELECT code,name,industry,price FROM market_observations WHERE trade_date=?", (day,)
        )
    }
    payload, events, sectors = {}, [], defaultdict(list)
    counts = [0] * len(WINDOWS)
    for code, seq in samples.items():
        b = seq[-1]
        if b[1] != m or code not in info:
            continue
        _, name, industry, price = info[code]
        speeds = [(y[4] - x[4]) * 60 / (y[2] - x[2]) for x, y in zip(seq, seq[1:])]
        data = list(b[2:]) + [None] * len(WINDOWS)
        payload[code] = data
        for i, w in enumerate(WINDOWS):
            if len(speeds) < w:
                continue
            a = seq[-1 - w]
            speed = (b[4] - a[4]) * 60 / (b[2] - a[2])
            data[5 + i] = round(speed, 2)
            hist = [d[5 + i] for d in prior[code] if d[4] == b[6] and d[5 + i] is not None]
            recent = speeds[-w - 10 : -w]
            if len(hist) < 5 and len(recent) < 3:
                continue
            base = median(hist if len(hist) >= 5 else recent)
            if base <= 0:
                continue
            counts[i] += 1
            multiple = speed / base
            move = round(b[3] - a[3], 4)
            hit = multiple >= 2 and abs(move) >= 0.2
            score = min(10, multiple) * (1 + min(3, abs(move))) if hit else 0
            net = None if a[5] is None or b[5] is None else b[5] - a[5]
            if industry and industry not in ("-", "未知", "未分类"):
                sectors[w, industry].append((score, net))
            if hit and price and price > 0:
                events.append(
                    (
                        day,
                        m,
                        w,
                        code,
                        name,
                        industry,
                        price,
                        move,
                        round(multiple, 2),
                        round(score, 3),
                        len(hist),
                        net,
                    )
                )
    if not payload:
        return
    # Freeze industry membership before later backfills or sector reclassifications.
    if not c.execute("SELECT 1 FROM constituents WHERE day=? LIMIT 1", (day,)).fetchone():
        c.execute(
            """INSERT OR IGNORE INTO constituents SELECT trade_date,code,industry,previous_close
            FROM market_observations WHERE trade_date=?""",
            (day,),
        )
    for table in ("pulse_log", "rotations"):
        c.execute(f"DELETE FROM {table} WHERE day=? AND m=?", (day, m))
    c.execute("INSERT OR REPLACE INTO archive VALUES(?,?,?)", (day, m, pack(payload)))
    c.executemany("INSERT INTO pulse_log VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", events)
    for (w, industry), rows in sectors.items():
        hits = sum(s > 0 for s, _ in rows)
        if hits >= 2:
            nets = [v for _, v in rows if v is not None]
            c.execute(
                "INSERT INTO rotations VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    day,
                    m,
                    w,
                    industry,
                    hits,
                    len(rows),
                    round(sum(s for s, _ in rows) / len(rows), 3),
                    sum(nets) if nets else None,
                    len(nets),
                ),
            )
    pct = [d[1] for d in payload.values()]
    breadth = 100 * sum(x > 0 for x in pct) / len(pct)
    strong = 100 * (sum(x > 5 for x in pct) - sum(x < -5 for x in pct)) / len(pct)
    score = 0.6 * breadth + 0.4 * max(0, min(100, 50 + strong * 5))
    c.execute(
        "INSERT OR REPLACE INTO mood VALUES(?,?,?,?,?,?,?,?)",
        (
            day,
            m,
            round(score, 1),
            round(breadth, 1),
            round(strong, 2),
            len(pct),
            next(iter(payload.values()))[4],
            json.dumps(counts),
        ),
    )


def settle(c, today, full=False):
    """First hit per code/window/day. Only calendar-confirmed completed sessions."""
    days = [r[0] for r in c.execute("SELECT day FROM sessions WHERE day<=? ORDER BY day", (today,))]
    index = {d: i for i, d in enumerate(days)}
    limit = -1 if full else 30
    for (d,) in c.execute(
        "SELECT DISTINCT day FROM pulse_log ORDER BY day DESC LIMIT ?", (limit,)
    ).fetchall():
        if d not in index:
            continue
        for h in HORIZONS:
            i = index[d] + h
            if i >= len(days):
                continue
            target = days[i]
            c.execute(
                """
                INSERT OR IGNORE INTO outcomes
                SELECT p.day,p.code,p.w,?,round(100*(coalesce(b.close,o.price)/p.price-1),3)
                FROM pulse_log p JOIN (
                    SELECT code,w,min(m) m FROM pulse_log WHERE day=? GROUP BY code,w
                ) x ON p.code=x.code AND p.w=x.w AND p.m=x.m
                LEFT JOIN bars b ON b.code=p.code AND b.day=?
                LEFT JOIN market_observations o ON o.trade_date=? AND o.code=p.code
                    AND substr(o.captured_at,12,5)>='15:00' AND o.volume>0
                WHERE p.day=? AND p.price>0 AND coalesce(b.close,o.price)>0
            """,
                (h, d, target, target, d),
            )
        if full:
            # Release the writer between days during the historical catch-up.
            c.commit()


def process(day, m):
    with connection() as c:
        if not c.execute("SELECT 1 FROM minutes WHERE day=? AND m=? LIMIT 1", (day, m)).fetchone():
            return
        snapshot(c, day, m)
        if m == 900:
            settle(c, day)


def report(w, code):
    with connection() as c:
        c.execute("BEGIN")
        row = c.execute("SELECT * FROM mood ORDER BY day DESC,m DESC LIMIT 1").fetchone()
        day, m = (row["day"], row["m"]) if row else ("", 0)
        condition = " AND code=?" if code else ""
        params = (w, code) if code else (w,)
        events = query(
            c,
            """SELECT * FROM pulse_log WHERE w=?"""
            + condition
            + " ORDER BY day DESC,m DESC,score DESC LIMIT 60",
            *params,
        )
        outcomes = query(
            c,
            """SELECT h,count(*) n,round(avg(ret),2) mean,
            round(100.0*avg(ret>0),1) win FROM outcomes WHERE w=?"""
            + condition
            + " GROUP BY h",
            *params,
        )
        if events:
            # One indexed lookup per distinct pair inside a single statement.
            pairs = sorted({(event["day"], event["code"]) for event in events})
            keys = ",".join("(?,?)" for _ in pairs)
            summary = {}
            for day_key, stock, first, horizon, ret in c.execute(
                f"""WITH recent(d,s) AS (VALUES {keys}),
                first_hit AS (
                  SELECT d,s,min(p.m) m FROM recent CROSS JOIN pulse_log p INDEXED BY pulse_code_period
                  ON p.day=d AND p.code=s AND p.w=? GROUP BY d,s)
                SELECT d,s,m,h,ret FROM first_hit LEFT JOIN outcomes o
                ON o.day=d AND o.code=s AND o.w=?""",
                (*[x for pair in pairs for x in pair], w, w),
            ):
                _, returns = summary.setdefault((day_key, stock), (first, {}))
                if horizon is not None:
                    returns[horizon] = ret
            for event in events:
                first, returns = summary[(event["day"], event["code"])]
                event["first"] = first == event["m"]
                event["returns"] = returns if event["first"] else {}
        sectors = query(
            c,
            """WITH series AS (
          SELECT *,min(m) OVER (PARTITION BY industry) first,
          row_number() OVER (PARTITION BY industry ORDER BY m DESC) seq
          FROM rotations WHERE day=? AND w=?)
          SELECT * FROM series WHERE seq=1 ORDER BY m DESC,score DESC LIMIT 20""",
            day,
            w,
        )
        watch = query(
            c,
            """SELECT f.code,o.name,o.pct_change,
            (SELECT max(m) FROM pulse_log p WHERE p.day=? AND p.code=f.code AND w=?) last,
            a.state FROM favorites f LEFT JOIN market_observations o
            ON o.code=f.code AND o.trade_date=(SELECT max(trade_date) FROM market_observations)
            LEFT JOIN alerts a ON a.code=f.code AND a.day=? ORDER BY last DESC""",
            day,
            w,
            day,
        )
        stats = query(
            c, """SELECT state,years,count(*) n,sum(rows) records FROM history_queue GROUP BY state,years"""
        )
        return dict(
            mood=dict(row) if row else None,
            events=events,
            sectors=sectors,
            watch=watch,
            outcomes=outcomes,
            history=stats,
            hook=bool(HOOK),
            active=bool(c.execute("SELECT 1 FROM history_state WHERE active=1").fetchone()),
            calendar=c.execute("SELECT max(day) FROM sessions").fetchone()[0],
            archive_days=c.execute("SELECT count(DISTINCT day) FROM mood").fetchone()[0],
            trend=query(c, "SELECT m,score FROM mood WHERE day=? ORDER BY m", day),
            profile=query(
                c,
                """SELECT day,count(*) n,round(max(multiple),2) peak,
                    round(min(move),2) low,round(max(move),2) high FROM pulse_log
                    WHERE code=? AND w=? GROUP BY day ORDER BY day DESC LIMIT 20""",
                code,
                w,
            )
            if code
            else [],
        )
