"""NAS market desk. All portfolio actions are local simulations."""

from collections import defaultdict
from datetime import datetime

from app.common import limits
from app.errors import ServiceError
from app.providers.eastmoney import CN_TZ
from app.storage.database import connection
from app.storage.market import SNAPSHOT
from app.storage.queries import query


def save_opening(c, batch):
    t = batch.captured_at
    if not 565 <= t.hour * 60 + t.minute < 570 or t.weekday() >= 5:
        return 0
    values = [
        (
            t.date().isoformat(),
            q.code,
            q.name,
            q.industry,
            round(100 * (q.open_price / q.previous_close - 1), 2),
            q.amount,
            t.isoformat(),
            batch.source,
        )
        for q in batch.quotes
        if (q.open_price or 0) > 0
        and (q.previous_close or 0) > 0
        and (q.amount or 0) > 0
        and (q.volume or 0) > 0
    ]
    c.executemany("INSERT OR REPLACE INTO opening VALUES(?,?,?,?,?,?,?,?)", values)
    return len(values)


def opening():
    with connection() as c:
        day = c.execute("SELECT max(day) FROM opening").fetchone()[0]
        rows = query(
            c,
            """SELECT *, (SELECT avg(amount) FROM
            (SELECT amount FROM opening h WHERE h.code=o.code AND h.day<o.day
            ORDER BY day DESC LIMIT 10)) baseline FROM opening o WHERE day=?""",
            day,
        )
    for r in rows:
        r["ratio"] = round(r["amount"] / r["baseline"], 2) if r["baseline"] else None
    return dict(
        day=day,
        total=len(rows),
        positive=sum(r["gap"] > 0 for r in rows),
        items=sorted(rows, key=lambda r: -abs(r["gap"]) * min(5, r["ratio"] or 1))[:60],
    )


def heat(w: int = 5):
    if w not in (1, 3, 5, 15, 30):
        raise ServiceError(422, "周期无效")
    with connection() as c:
        day = c.execute("SELECT max(day) FROM mood").fetchone()[0]
        rows = query(
            c,
            """SELECT m,industry,score,net,hits,covered FROM rotations
                        WHERE day=? AND w=? ORDER BY m""",
            day,
            w,
        )
        samples = [r[0] for r in c.execute("SELECT m FROM mood WHERE day=?", (day,))]

    def bucket(m):
        return min((m - 570) // 15, 7) if m <= 690 else 8 + min((m - 780) // 15, 7)

    cells = defaultdict(lambda: [None] * 16)
    for r in rows:
        i = bucket(r["m"])
        row = cells[r["industry"]]
        if not row[i] or row[i]["score"] <= r["score"]:
            row[i] = r
    order = sorted(cells, key=lambda k: -sum(v["score"] for v in cells[k] if v))
    return dict(
        day=day,
        sampled=sorted(set(map(bucket, samples))),
        items=[dict(name=k, cells=cells[k]) for k in order[:25]],
    )


def screening(c):
    day, stamp = c.execute("""SELECT trade_date,max(captured_at) FROM market_observations
        WHERE trade_date=(SELECT max(trade_date) FROM market_observations)""").fetchone()
    if not day:
        return dict(day=None, captured_at=None, items=[], previous=None, promotion=None, eligible=0)
    previous = [
        r[0] for r in c.execute("SELECT day FROM sessions WHERE day<? ORDER BY day DESC LIMIT 20", (day,))
    ]
    confirmed = c.execute("SELECT 1 FROM sessions WHERE day=?", (day,)).fetchone()
    if not confirmed:
        previous = []
    rows = query(
        c,
        f"""SELECT code,name,industry,price,pct_change pct,turnover_rate turnover,
        high_price,previous_close,volume,captured_at,sealed FROM {SNAPSHOT} WHERE trade_date=? AND price>0""",
        day,
    )
    history = defaultdict(dict)
    if previous:
        for table, dt, close, extra in [
            ("market_observations", "trade_date", "price", "AND substr(captured_at,12,5)>='15:00'"),
            ("bars", "day", "close", ""),
        ]:
            for code, d, p, pct in c.execute(
                f"""SELECT code,{dt},{close},pct_change FROM {table}
                  WHERE {dt}>=? AND {dt}<? AND {close}>0 AND volume>0 {extra}""".replace(
                    "pct_change", "pct" if table == "bars" else "pct_change"
                ),
                (previous[-1], day),
            ):
                history[code][d] = (p, pct)
    pulse = {
        r[0]: r[1:]
        for r in c.execute(
            """SELECT code,max(multiple),count(*) FROM pulse_log
            WHERE day=? AND w=5 AND move>0 GROUP BY code""",
            (day,),
        )
    }
    eligible = promoted = 0
    for r in rows:
        threshold = limits(r["name"])
        h = history[r["code"]]
        prices = [h[d][0] for d in previous if d in h]
        position = None
        if len(prices) >= 15 and max(prices) > min(prices):
            position = round((r["price"] - min(prices)) * 100 / (max(prices) - min(prices)), 1)
        streak = 0
        known = False
        for d in previous:
            if d not in h or h[d][1] is None:
                break
            if h[d][1] < threshold:
                known = True
                break
            streak += 1
        live = (r["volume"] or 0) > 0 and r["pct"] is not None
        sealed = bool(r.pop("sealed"))
        touched = bool(
            live
            and r["high_price"]
            and r["previous_close"]
            and r["previous_close"] > 0
            and 100 * (r["high_price"] / r["previous_close"] - 1) >= threshold - 1e-6
        )
        if live and streak:
            eligible += 1
            promoted += int(sealed)
        peak, hits = pulse.get(r["code"], (None, 0))
        r.update(
            position=position,
            peak=peak,
            hits=hits,
            streak=streak + 1 if sealed else 0,
            known=known,
            broken=touched and not sealed,
            quiet=bool(
                live
                and position is not None
                and position <= 35
                and -2 <= r["pct"] <= 4
                and hits >= 2
                and peak >= 2
            ),
        )
    return dict(
        day=day,
        captured_at=stamp,
        previous=previous[0] if previous else None,
        items=rows,
        eligible=eligible,
        promotion=round(promoted * 100 / eligible, 1) if eligible else None,
    )


def screen():
    with connection() as c:
        c.execute("BEGIN")
        return screening(c)


def chart(code: str):
    with connection() as c:
        daily = query(
            c,
            """SELECT day,open,close,low,high,volume FROM bars WHERE code=?
          UNION ALL SELECT trade_date,open_price,price,low_price,high_price,volume
          FROM market_observations o WHERE code=? AND NOT EXISTS
          (SELECT 1 FROM bars b WHERE b.code=o.code AND b.day=o.trade_date)
          ORDER BY 1 DESC LIMIT 250""",
            code,
            code,
        )
        events = {
            r[0]: r[1:]
            for r in c.execute(
                """SELECT day,count(*),max(multiple)
          FROM pulse_log WHERE code=? GROUP BY day""",
                (code,),
            )
        }
    result = []
    for r in reversed(daily):
        if all((r[k] or 0) > 0 for k in ("open", "close", "low", "high", "volume")):
            r["hits"], r["peak"] = events.get(r["day"], (0, None))
            result.append(r)
    return result


def quality():
    with connection() as c:
        runs = query(
            c,
            """SELECT started_at,completed_at,status,source,stock_count,
            signal_count FROM refresh_runs ORDER BY id DESC LIMIT 30""",
        )
        day, stamp, n, missing, unknown = c.execute("""SELECT max(trade_date),max(captured_at),count(*),
            sum(price IS NULL OR price<=0),sum(coalesce(industry,'') IN ('','-','未知'))
            FROM market_observations WHERE trade_date=(SELECT max(trade_date) FROM market_observations)""").fetchone()
        calendar = c.execute("SELECT max(day) FROM sessions").fetchone()[0]
        baseline = c.execute("""SELECT max(stock_count) FROM (SELECT stock_count FROM refresh_runs
            WHERE status='success' ORDER BY id DESC LIMIT 50)""").fetchone()[0]
        size = c.execute("PRAGMA page_count").fetchone()[0] * c.execute("PRAGMA page_size").fetchone()[0]
        slots = [x[0] for x in c.execute("SELECT m FROM mood WHERE day=? ORDER BY m", (day,))]
        gaps = (
            [m for m in range(570, slots[-1] + 1) if (m <= 690 or m >= 780) and m not in slots]
            if slots
            else []
        )
        now = datetime.now(CN_TZ)
        age = (
            round((now - datetime.fromisoformat(stamp).replace(tzinfo=CN_TZ)).total_seconds() / 60)
            if stamp
            else None
        )
        active = bool(c.execute("SELECT 1 FROM sessions WHERE day=?", (now.date().isoformat(),)).fetchone())
        minute = now.hour * 60 + now.minute
    return dict(
        day=day,
        stamp=stamp,
        total=n,
        missing=missing,
        unknown=unknown,
        baseline=baseline,
        calendar=calendar,
        size=round(size / 1048576, 1),
        slots=len(slots),
        gaps=gaps,
        runs=runs,
        age=age,
        stale=active and (573 <= minute <= 690 or 783 <= minute <= 900) and (age is None or age > 3),
    )


def book(c, day):
    cash = 100000
    positions = defaultdict(lambda: dict(qty=0, basis=0, available=0))
    for r in c.execute("SELECT * FROM paper WHERE state='已成交' ORDER BY id"):
        pos = positions[r["code"]]
        n = r["qty"]
        if r["side"] == "buy":
            value = r["price"] * n + r["fee"]
            cash -= value
            pos["basis"] += value
            pos["qty"] += n
            if r["day"] < day:
                pos["available"] += n
        else:
            cash += r["price"] * n - r["fee"]
            pos["basis"] -= n * pos["basis"] / pos["qty"]
            pos["qty"] -= n
            pos["available"] -= n
    return cash, positions


def match(c, batch):
    t = batch.captured_at
    day = t.date().isoformat()
    if not (570 <= t.hour * 60 + t.minute <= 690 or 780 <= t.hour * 60 + t.minute <= 900):
        return
    orders = query(c, "SELECT * FROM paper WHERE state='待撮合' ORDER BY id")
    if not orders:
        return
    quotes = {q.code: q for q in batch.quotes}
    for order in orders:
        if order["stamp"] >= t.isoformat():
            continue
        q = quotes.get(order["code"])
        if not q or not q.price or q.price <= 0 or not q.volume or q.pct_change is None:
            continue
        buy = order["side"] == "buy"
        if (q.pct_change if buy else -q.pct_change) >= limits(q.name):
            continue
        cash, positions = book(c, day)
        pos = positions[q.code]
        qty = order["qty"]
        price = round(q.price * (1.0003 if buy else 0.9997), 4)
        fee = round(price * qty * 0.0005, 2)
        ok = cash >= price * qty + fee if buy else pos["available"] >= qty
        if not ok:
            c.execute("UPDATE paper SET state='余额或可卖不足' WHERE id=?", (order["id"],))
            continue
        profit = None if buy else round(price * qty - fee - pos["basis"] * qty / pos["qty"], 2)
        c.execute(
            """UPDATE paper SET state='已成交',day=?,price=?,fee=?,profit=?,stamp=? WHERE id=?""",
            (day, price, fee, profit, t.isoformat(), order["id"]),
        )


def order(code: str, side: str, qty: int):
    now = datetime.now(CN_TZ)
    with connection() as c:
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM market_observations WHERE code=? LIMIT 1", (code,)).fetchone():
            raise ServiceError(422, "股票池未找到该股票")
        if c.execute("SELECT 1 FROM paper WHERE state='待撮合' AND code=?", (code,)).fetchone():
            raise ServiceError(409, "该股已有待撮合委托，请先撤销")
        c.execute(
            "INSERT INTO paper(day,code,side,qty,state,stamp) VALUES(?,?,?,?,'待撮合',?)",
            (now.date().isoformat(), code, side, qty, now.isoformat()),
        )
    return {"ok": True}


def cancel(id: int):
    with connection() as c:
        c.execute("UPDATE paper SET state='已撤销' WHERE id=? AND state='待撮合'", (id,))
    return {"ok": True}


def portfolio():
    with connection() as c:
        c.execute("BEGIN")
        cash, positions = book(c, datetime.now(CN_TZ).date().isoformat())
        items = []
        total = cash
        for code, pos in positions.items():
            if not pos["qty"]:
                continue
            name, price, day = c.execute(
                """SELECT name,price,trade_date FROM market_observations
                WHERE code=? AND price>0 ORDER BY trade_date DESC LIMIT 1""",
                (code,),
            ).fetchone()
            total += price * pos["qty"]
            items.append(
                dict(
                    code=code,
                    name=name,
                    day=day,
                    price=price,
                    qty=pos["qty"],
                    available=pos["available"],
                    pnl=round(price * pos["qty"] - pos["basis"], 2),
                )
            )
        return dict(
            cash=round(cash, 2),
            total=round(total, 2),
            items=items,
            orders=query(c, "SELECT * FROM paper ORDER BY state='待撮合' DESC,id DESC LIMIT 100"),
        )
