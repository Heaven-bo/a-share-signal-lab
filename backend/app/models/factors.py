"""End-of-day equity panel. Features and forward outcomes use separate access paths."""

import json
import zlib
from dataclasses import dataclass

import numpy as np

WINDOWS = (3, 5, 10, 20, 60)
HORIZON = 5
LOOKBACK = 250
MIN_UNIVERSE = 30
PANEL_FIELDS = ("open", "high", "low", "close", "amount", "pct")
BASIC = [
    "日涨跌幅",
    "开盘缺口",
    "日内涨跌",
    "振幅",
    "收盘区间位置",
    "上影占比",
    "下影占比",
    "对数成交额",
    "相对市场涨幅",
    "上涨家数占比",
    "涨超5%占比",
    "市场涨幅离散度",
    "上证日内涨跌",
]
ROLLING = [
    "区间涨跌",
    "日涨跌波动",
    "上涨日占比",
    "收盘区间位置",
    "距最高收盘",
    "均线偏离",
    "区间振幅",
    "成交额倍数",
    "平均日内涨跌",
    "下行波动",
    "平均日振幅",
]
EXTRA = [
    "换手率",
    "行业相对涨幅",
    "同行上涨占比",
    "首动时间",
    "首动变动",
    "首动速度倍数",
    "向上异动分钟",
    "向下异动分钟",
    "首动主力净额占成交额",
    "行业共振分钟",
    "尾盘上涨占比",
    "尾盘5分速度占比",
    "尾盘累计主力净额占比",
]
NAMES = BASIC + [f"{w}日{k}" for w in WINDOWS for k in ROLLING] + EXTRA
CORE = len(BASIC) + 4 * len(ROLLING)


@dataclass
class Panel:
    days: list
    codes: list
    values: np.ndarray
    index: dict
    names: dict

    def __post_init__(self):
        self.columns = {code: j for j, code in enumerate(self.codes)}


def panel(c, days):
    bounds = (days[0], days[-1])
    codes = [
        r[0]
        for r in c.execute(
            """
        SELECT code FROM bars WHERE day BETWEEN ? AND ?
        UNION SELECT code FROM market_observations WHERE trade_date BETWEEN ? AND ?
        ORDER BY code""",
            bounds * 2,
        )
    ]
    by_date = {day: i for i, day in enumerate(days)}
    data = np.full((len(PANEL_FIELDS), len(days), len(codes)), np.nan, dtype=np.float64)
    names = dict(c.execute("SELECT code,name FROM market_observations WHERE trade_date=?", (days[-1],)))
    index = {
        d: 100 * (cl / op - 1)
        for d, op, cl in c.execute(
            "SELECT day,open,close FROM benchmark WHERE day BETWEEN ? AND ? AND open>0 AND close>0", bounds
        )
    }
    p = Panel(days, codes, data, index, names)
    # Prefer a completed, traded live observation over a downloaded bar.
    for d, code, op, hi, lo, cl, amount, pct in c.execute(
        """
        SELECT day,code,open,high,low,close,amount,pct FROM bars
        WHERE day BETWEEN ? AND ? AND volume>0 AND close>0
        UNION ALL
        SELECT trade_date,code,open_price,high_price,low_price,price,amount,pct_change
        FROM market_observations WHERE trade_date BETWEEN ? AND ? AND volume>0 AND price>0
        AND substr(captured_at,12,5)>='15:00'""",
        bounds * 2,
    ):
        i = by_date.get(d)
        if i is None:
            continue
        j = p.columns[code]
        data[:, i, j] = op, hi, lo, cl, amount, pct
    data[~np.isfinite(data)] = np.nan
    data[:5][data[:5] <= 0] = np.nan
    return p


def context(c, p, i, ret, amount):
    """Optional sources stay missing on days before collection began."""
    day = p.days[i]
    values = np.full((len(EXTRA), len(p.codes)), np.nan)
    peers = {}
    for code, turn in c.execute(
        """SELECT code,turnover_rate FROM market_observations
        WHERE trade_date=? AND volume>0 AND substr(captured_at,12,5)>='15:00'""",
        (day,),
    ):
        values[0, p.columns[code]] = turn
    for code, sector in c.execute("SELECT code,industry FROM constituents WHERE day=?", (day,)):
        j = p.columns.get(code)
        if j is not None and sector not in (None, "", "未知", "-", "未分类") and np.isfinite(ret[j]):
            peers.setdefault(sector, []).append(j)
    rotation = dict(
        c.execute(
            """SELECT industry,count(*) FROM rotations
        WHERE day=? AND w=5 GROUP BY industry""",
            (day,),
        )
    )
    for sector, ids in peers.items():
        if len(ids) >= 4:
            r = ret[ids]
            values[1, ids] = r - (r.sum() - r) / (len(ids) - 1)
            values[2, ids] = 100 * ((r > 0).sum() - (r > 0).astype(int)) / (len(ids) - 1)
        if sector in rotation:
            values[9, ids] = rotation[sector]
    for code, m, move, multiple, net in c.execute(
        """SELECT code,m,move,multiple,net FROM pulse_log
        WHERE day=? AND w=5 ORDER BY m""",
        (day,),
    ):
        j = p.columns.get(code)
        if j is None:
            continue
        if np.isnan(values[3, j]):
            values[3:8, j] = (m - 570 - (90 if m >= 780 else 0), move, multiple, 0, 0)
            if net is not None:
                values[8, j] = 100 * net / amount[j]
        values[6 if move > 0 else 7, j] += 1
    last = c.execute(
        """SELECT a.data,b.breadth FROM archive a JOIN mood b USING(day,m)
        WHERE a.day=? AND a.m BETWEEN 890 AND 900 ORDER BY a.m DESC LIMIT 1""",
        (day,),
    ).fetchone()
    if last:
        for code, row in json.loads(zlib.decompress(last[0])).items():
            j = p.columns.get(code)
            if j is None or len(row) < 8 or not row[2] or row[2] <= 0:
                continue
            values[10, j] = last[1]
            if row[7] is not None:
                values[11, j] = 500 * row[7] / row[2]
            if row[3] is not None:
                values[12, j] = 100 * row[3] / row[2]
    return values


@np.errstate(divide="ignore", invalid="ignore")
def features(c, p, i):
    """All slices end at i. Only the previous 60 sessions may be read."""
    start = max(0, i - 60)
    op, hi, lo, cl, amount, pct = p.values[:, start : i + 1]
    prev = np.roll(cl, 1, axis=0)
    prev[0] = np.nan
    ret = np.where(np.isfinite(pct), pct, 100 * (cl / prev - 1))
    r = ret[-1]
    good = np.isfinite(r)
    close, opening, high, low = cl[-1], op[-1], hi[-1], lo[-1]
    spread = high - low
    intraday = 100 * (cl / op - 1)
    amp = 100 * (hi - lo) / prev
    market = r[good]
    level = 100 * (market > 0).mean() if market.size else np.nan

    def all_stocks(x):
        return np.full_like(r, x)

    fields = [
        r,
        100 * (opening / prev[-1] - 1),
        intraday[-1],
        amp[-1],
        100 * (close - low) / spread,
        100 * (high - np.maximum(close, opening)) / spread,
        100 * (np.minimum(close, opening) - low) / spread,
        np.log(amount[-1]),
        r - (np.median(market) if market.size else np.nan),
        all_stocks(level),
        all_stocks(100 * (market > 5).mean() if market.size else np.nan),
        all_stocks(market.std() if market.size else np.nan),
        all_stocks(p.index.get(p.days[i], np.nan)),
    ]
    for w in WINDOWS:
        if len(cl) <= w:
            fields.extend([all_stocks(np.nan)] * len(ROLLING))
            continue
        prices = cl[-w:]
        returns = ret[-w:]
        top, bottom = prices.max(axis=0), prices.min(axis=0)
        fields.extend(
            [
                100 * (close / cl[-w - 1] - 1),
                returns.std(axis=0),
                np.where(np.isfinite(returns).all(axis=0), 100 * (returns > 0).mean(axis=0), np.nan),
                100 * (close - bottom) / (top - bottom),
                100 * (close / top - 1),
                100 * (close / prices.mean(axis=0) - 1),
                100 * (hi[-w:].max(axis=0) / lo[-w:].min(axis=0) - 1),
                amount[-1] / amount[-w - 1 : -1].mean(axis=0),
                intraday[-w:].mean(axis=0),
                np.sqrt(np.mean(np.minimum(returns, 0) ** 2, axis=0)),
                amp[-w:].mean(axis=0),
            ]
        )
    fields.extend(context(c, p, i, r, amount[-1]))
    x = np.asarray(fields, dtype=np.float32).T
    x[~np.isfinite(x)] = np.nan
    valid = (len(cl) >= 21) & np.isfinite(cl[-21:]).all(axis=0) & good & np.isfinite(amount[-1])
    # Exclude extreme moves where the unadjusted price series is suspect.
    valid &= (np.abs(r) < 11) & np.isfinite(opening)
    return x, valid


@np.errstate(divide="ignore", invalid="ignore")
def outcome(p, i):
    """Shared labels for retrospective testing and subsequent live settlement."""
    op, _, _, cl, _, _ = p.values
    if i + HORIZON >= len(p.days):
        return None
    entry = op[i + 1]
    path = 100 * (cl[i + 1 : i + HORIZON + 1] / entry - 1)
    valid = np.isfinite(path).all(axis=0) & np.isfinite(entry) & (np.abs(entry / cl[i] - 1) < 0.0997 - 1e-9)
    if valid.sum() < MIN_UNIVERSE:
        return None
    ret = path[-1].copy()
    ret[~valid] = np.nan
    adverse = np.minimum(0, path.min(axis=0))
    adverse[~valid] = np.nan
    return ret, ret - np.median(ret[valid]), adverse
