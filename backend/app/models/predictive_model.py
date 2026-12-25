"""基于经典 Logistic Regression 的强势信号次日涨跌预测模块。

核心思路：
- 把问题建模为二分类：明日涨（>0） vs 明日不涨（<=0）。
- 特征全部来自系统已采集的日度横截面数据，避免引入外部数据。
- 使用 L2 正则化 Logistic Regression + StandardScaler，平衡可解释性与泛化能力。
- 训练采用时间序列 Walk-Forward 交叉验证，降低未来信息泄漏。
"""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.storage.database import connection

MIN_SAMPLES = 200
FEATURE_NAMES = [
    "ret_1",
    "ret_3",
    "ret_5",
    "vol_5",
    "turnover_1",
    "turnover_ratio",
    "amplitude_1",
    "limit_up_5",
    "gt5_5",
    "sector_avg_today",
    "market_breadth_1",
]


def _as_float(value: Any) -> float:
    try:
        return float(value) if value is not None else 0.0
    except (TypeError, ValueError):
        return 0.0


def _recent_trade_dates(conn, days: int) -> list[str]:
    rows = conn.execute(
        "SELECT DISTINCT trade_date FROM market_observations WHERE substr(captured_at,12,5)>='15:00' AND volume>0 ORDER BY trade_date DESC LIMIT ?",
        (max(1, days),),
    ).fetchall()
    return [row["trade_date"] for row in rows]


def _load_stock_series(conn: Any, dates: list[str]) -> dict[str, list[dict[str, Any]]]:
    if not dates:
        return {}
    placeholders = ",".join("?" for _ in dates)
    rows = conn.execute(
        f"""
        SELECT code, name, industry, trade_date, pct_change, turnover_rate, amplitude
        FROM market_observations
        WHERE trade_date IN ({placeholders}) AND substr(captured_at,12,5)>='15:00'
          AND volume>0 AND price>0 AND pct_change IS NOT NULL
        ORDER BY code, trade_date
        """,
        dates,
    ).fetchall()
    series: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        series.setdefault(row["code"], []).append(dict(row))
    return series


def _daily_breadth(conn: Any, dates: list[str]) -> dict[str, float]:
    """计算每日市场广度：涨幅超过 5% 的股票占比。"""
    if not dates:
        return {}
    placeholders = ",".join("?" for _ in dates)
    rows = conn.execute(
        f"""
        SELECT
            trade_date,
            COUNT(*) AS total,
            SUM(CASE WHEN pct_change > 5 THEN 1 ELSE 0 END) AS strong
        FROM market_observations
        WHERE trade_date IN ({placeholders}) AND substr(captured_at,12,5)>='15:00'
          AND volume>0 AND price>0 AND pct_change IS NOT NULL
        GROUP BY trade_date
        """,
        dates,
    ).fetchall()
    return {row["trade_date"]: (row["strong"] / row["total"] * 100) if row["total"] else 0.0 for row in rows}


def _sector_momentum(conn: Any, dates: list[str]) -> dict[str, dict[str, float]]:
    """按交易日、行业聚合当日平均涨跌。"""
    if not dates:
        return {}
    placeholders = ",".join("?" for _ in dates)
    rows = conn.execute(
        f"""
        SELECT trade_date, COALESCE(NULLIF(industry, ''), '未分类') AS industry, AVG(pct_change) AS avg_ret
        FROM market_observations
        WHERE trade_date IN ({placeholders}) AND substr(captured_at,12,5)>='15:00'
          AND volume>0 AND price>0 AND pct_change IS NOT NULL
        GROUP BY trade_date, COALESCE(NULLIF(industry, ''), '未分类')
        """,
        dates,
    ).fetchall()
    result: dict[str, dict[str, float]] = {}
    for row in rows:
        result.setdefault(row["trade_date"], {})[row["industry"]] = _as_float(row["avg_ret"])
    return result


def _build_signal_features(
    code: str,
    series: list[dict[str, Any]],
    index: int,
    sector_momentum: dict[str, dict[str, float]],
    breadth: dict[str, float],
) -> dict[str, float] | None:
    """为某一天触发信号的某只股票构建特征向量。"""
    if index < 5 or index >= len(series) - 1:
        return None

    today = series[index]
    past = series[index - 5 : index]
    past_returns = [_as_float(d["pct_change"]) for d in past]

    ret_1 = past_returns[-1]
    ret_3 = sum(past_returns[-3:])
    ret_5 = sum(past_returns)
    vol_5 = float(np.std(past_returns)) if len(past_returns) > 1 else 0.0

    turnover_1 = _as_float(past[-1]["turnover_rate"])
    turnover_avg_5 = sum(_as_float(d["turnover_rate"]) for d in past) / 5
    turnover_ratio = turnover_1 / turnover_avg_5 if turnover_avg_5 > 0 else 1.0

    amplitude_1 = _as_float(past[-1]["amplitude"])

    limit_up_5 = sum(1 for d in past if _as_float(d["pct_change"]) >= 9.97)
    gt5_5 = sum(1 for d in past if _as_float(d["pct_change"]) > 5.0)

    industry = today.get("industry") or "未分类"
    sector_avg_today = sector_momentum.get(today["trade_date"], {}).get(industry, 0.0)
    market_breadth_1 = breadth.get(today["trade_date"], 0.0)

    return {
        "ret_1": ret_1,
        "ret_3": ret_3,
        "ret_5": ret_5,
        "vol_5": vol_5,
        "turnover_1": turnover_1,
        "turnover_ratio": turnover_ratio,
        "amplitude_1": amplitude_1,
        "limit_up_5": limit_up_5,
        "gt5_5": gt5_5,
        "sector_avg_today": sector_avg_today,
        "market_breadth_1": market_breadth_1,
    }


def _prepare_training_data(conn):
    dates = _recent_trade_dates(conn, 250)
    if len(dates) < 10:
        return []
    sessions = [
        r[0]
        for r in conn.execute(
            "SELECT day FROM sessions WHERE day BETWEEN ? AND ? ORDER BY day", (dates[-1], dates[0])
        )
    ]
    positions = {day: i for i, day in enumerate(sessions)}
    sectors = _sector_momentum(conn, dates)
    breadth = _daily_breadth(conn, dates)
    records = []
    for code, series in _load_stock_series(conn, dates).items():
        for i in range(5, len(series) - 1):
            day = series[i]["trade_date"]
            j = positions.get(day)
            if series[i]["pct_change"] <= 5 or j is None or j < 5:
                continue
            if [r["trade_date"] for r in series[i - 5 : i + 2]] != sessions[j - 5 : j + 2]:
                continue
            features = _build_signal_features(code, series, i, sectors, breadth)
            records.append(
                (
                    day,
                    series[i + 1]["trade_date"],
                    [features[k] for k in FEATURE_NAMES],
                    int(series[i + 1]["pct_change"] > 0),
                )
            )
    return sorted(records, key=lambda r: r[0])


def date_folds(records):
    dates = np.unique([r[0] for r in records])
    if len(dates) < 20:
        return
    for _, test in TimeSeriesSplit(n_splits=5).split(dates):
        first, last = dates[test[0]], dates[test[-1]]
        # Labels must be observable before the first validation session.
        yield (
            [i for i, r in enumerate(records) if r[1] < first],
            [i for i, r in enumerate(records) if first <= r[0] <= last],
        )


def predictions():
    """Diagnostics only. Never rank stocks by uncalibrated probabilities."""
    with connection() as conn:
        conn.execute("BEGIN")
        rows = _prepare_training_data(conn)
    waiting = dict(
        meta=dict(
            status="waiting",
            message=(
                f"需要至少 {MIN_SAMPLES} 条已收盘样本、20 个信号日和 3 折有效验证。"
                "仅研究收盘涨超 5% 样本，训练标签须早于验证日。"
            ),
        ),
        metrics=None,
        items=[],
    )
    if len(rows) < MIN_SAMPLES:
        return waiting
    X = np.asarray([r[2] for r in rows])
    y = np.asarray([r[3] for r in rows])
    scores = []
    for train, test in date_folds(rows):
        if len(set(y[train])) < 2 or len(set(y[test])) < 2:
            continue
        model = Pipeline(
            [
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(max_iter=1000, class_weight="balanced")),
            ]
        )
        model.fit(X[train], y[train])
        probs = model.predict_proba(X[test])[:, 1]
        scores.append(
            [
                accuracy_score(y[test], probs >= 0.5),
                roc_auc_score(y[test], probs),
                accuracy_score(y[test], np.full(len(test), int(y[train].mean() >= 0.5))),
            ]
        )
    if len(scores) < 3:
        return waiting
    acc, auc, baseline = np.mean(scores, axis=0)
    return dict(
        meta=dict(status="ready", model="logistic_regression_l2", trained_at=rows[-1][1]),
        items=[],
        metrics=dict(
            sample_count=len(rows),
            positive_rate=round(float(y.mean()), 3),
            cv_accuracy_mean=round(float(acc), 3),
            cv_auc_mean=round(float(auc), 3),
            baseline=round(float(baseline), 3),
            folds=len(scores),
            coefficients={},
        ),
    )
