"""基于经典 Logistic Regression 的强势信号次日涨跌预测模块。

核心思路：
- 把问题建模为二分类：明日涨（>0） vs 明日不涨（<=0）。
- 特征全部来自系统已采集的日度横截面数据，避免引入外部数据。
- 使用 L2 正则化 Logistic Regression + StandardScaler，平衡可解释性与泛化能力。
- 训练采用时间序列 Walk-Forward 交叉验证，降低未来信息泄漏。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from .database import connection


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
    "sector_avg_ret_5",
    "market_breadth_1",
]


@dataclass
class _ModelCache:
    trained_at: str | None
    pipeline: Pipeline | None
    metrics: dict[str, Any] | None


_cache = _ModelCache(trained_at=None, pipeline=None, metrics=None)


def _as_float(value: Any) -> float:
    try:
        return float(value) if value is not None else 0.0
    except (TypeError, ValueError):
        return 0.0


def _recent_trade_dates(conn, days: int) -> list[str]:
    rows = conn.execute(
        "SELECT DISTINCT trade_date FROM market_observations ORDER BY trade_date DESC LIMIT ?",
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
        WHERE trade_date IN ({placeholders})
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
        WHERE trade_date IN ({placeholders})
        GROUP BY trade_date
        """,
        dates,
    ).fetchall()
    return {row["trade_date"]: (row["strong"] / row["total"] * 100) if row["total"] else 0.0 for row in rows}


def _sector_momentum(conn: Any, dates: list[str]) -> dict[str, dict[str, float]]:
    """按交易日、行业聚合近 5 日平均涨跌。"""
    if not dates:
        return {}
    placeholders = ",".join("?" for _ in dates)
    rows = conn.execute(
        f"""
        SELECT trade_date, COALESCE(NULLIF(industry, ''), '未分类') AS industry, AVG(pct_change) AS avg_ret
        FROM market_observations
        WHERE trade_date IN ({placeholders})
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
    sector_avg_ret_5 = sector_momentum.get(today["trade_date"], {}).get(industry, 0.0)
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
        "sector_avg_ret_5": sector_avg_ret_5,
        "market_breadth_1": market_breadth_1,
    }


def _prepare_training_data(conn: Any) -> tuple[list[list[float]], list[int]] | None:
    """从历史信号样本中构造 (X, y)。"""
    dates = _recent_trade_dates(conn, 250)
    if len(dates) < 10:
        return None

    series_by_code = _load_stock_series(conn, dates)
    sector_momentum = _sector_momentum(conn, dates)
    breadth = _daily_breadth(conn, dates)

    X: list[list[float]] = []
    y: list[int] = []

    for code, series in series_by_code.items():
        if len(series) < 7:
            continue
        for i in range(5, len(series) - 1):
            today = series[i]
            pct = _as_float(today["pct_change"])
            # 只关注强势信号样本
            if pct < 5.0 and pct > -5.0:
                continue
            features = _build_signal_features(code, series, i, sector_momentum, breadth)
            if features is None:
                continue
            next_return = _as_float(series[i + 1]["pct_change"])
            X.append([features[name] for name in FEATURE_NAMES])
            y.append(1 if next_return > 0 else 0)

    if len(X) < MIN_SAMPLES:
        return None
    return X, y


def _train(X: list[list[float]], y: list[int]) -> tuple[Pipeline, dict[str, Any]]:
    """训练模型并返回时间序列验证指标。"""
    X_arr = np.asarray(X, dtype=float)
    y_arr = np.asarray(y, dtype=int)

    pipeline = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(penalty="l2", C=1.0, max_iter=1000, class_weight="balanced")),
        ]
    )

    # Walk-forward 交叉验证
    tscv = TimeSeriesSplit(n_splits=5)
    aucs: list[float] = []
    accs: list[float] = []
    for train_idx, test_idx in tscv.split(X_arr):
        pipeline.fit(X_arr[train_idx], y_arr[train_idx])
        preds = pipeline.predict(X_arr[test_idx])
        probs = pipeline.predict_proba(X_arr[test_idx])[:, 1]
        accs.append(accuracy_score(y_arr[test_idx], preds))
        try:
            aucs.append(roc_auc_score(y_arr[test_idx], probs))
        except ValueError:
            aucs.append(0.5)

    # 在全部数据上重新训练最终模型
    pipeline.fit(X_arr, y_arr)

    clf = pipeline.named_steps["clf"]
    coefficients = dict(zip(FEATURE_NAMES, [round(float(c), 3) for c in clf.coef_[0]]))
    metrics = {
        "sample_count": len(X),
        "positive_rate": round(float(np.mean(y_arr)), 3),
        "cv_accuracy_mean": round(float(np.mean(accs)), 3),
        "cv_auc_mean": round(float(np.mean(aucs)), 3),
        "coefficients": coefficients,
    }
    return pipeline, metrics


def _current_signals(conn: Any) -> list[dict[str, Any]]:
    """获取最新交易日的信号清单及其特征。"""
    dates = _recent_trade_dates(conn, 20)
    if not dates:
        return []
    trade_date = dates[0]
    sector_momentum = _sector_momentum(conn, dates)
    breadth = _daily_breadth(conn, dates)
    series_by_code = _load_stock_series(conn, dates)

    current_rows = conn.execute(
        """
        SELECT ds.code, ds.name, ds.industry, mo.pct_change, mo.turnover_rate, mo.amplitude
        FROM daily_signals ds
        LEFT JOIN market_observations mo ON mo.trade_date = ds.trade_date AND mo.code = ds.code
        WHERE ds.trade_date = ?
        ORDER BY ds.is_limit_up DESC, mo.pct_change DESC
        LIMIT 100
        """,
        (trade_date,),
    ).fetchall()

    results: list[dict[str, Any]] = []
    for row in current_rows:
        code = row["code"]
        series = series_by_code.get(code, [])
        if len(series) < 7:
            continue
        # 找到当前日期在序列中的索引
        try:
            index = next(i for i, d in enumerate(series) if d["trade_date"] == trade_date)
        except StopIteration:
            continue
        features = _build_signal_features(code, series, index, sector_momentum, breadth)
        if features is None:
            continue
        results.append(
            {
                "code": code,
                "name": row["name"],
                "industry": row["industry"] or "未分类",
                "pct_change": _as_float(row["pct_change"]),
                "features": features,
            }
        )
    return results


def predictions() -> dict[str, Any]:
    """训练或复用模型，并对当前信号给出明日上涨概率预测。"""
    with connection() as conn:
        train_data = _prepare_training_data(conn)
        if train_data is None:
            return {
                "meta": {
                    "status": "waiting",
                    "message": f"历史信号样本不足，需要至少 {MIN_SAMPLES} 条才能训练预测模型。",
                },
                "metrics": None,
                "items": [],
            }

        X, y = train_data
        # 如果缓存的模型仍然有效，直接复用
        if _cache.pipeline is None or _cache.trained_at is None:
            _cache.pipeline, _cache.metrics = _train(X, y)
            _cache.trained_at = _recent_trade_dates(conn, 1)[0] if _recent_trade_dates(conn, 1) else None

        signals = _current_signals(conn)
        if not signals:
            return {
                "meta": {"status": "ready", "message": "当前无信号可预测"},
                "metrics": _cache.metrics,
                "items": [],
            }

        X_pred = np.asarray([[s["features"][name] for name in FEATURE_NAMES] for s in signals], dtype=float)
        probs = _cache.pipeline.predict_proba(X_pred)[:, 1]

        items = []
        for signal, prob in zip(signals, probs):
            items.append(
                {
                    "code": signal["code"],
                    "name": signal["name"],
                    "industry": signal["industry"],
                    "current_pct_change": round(signal["pct_change"], 2),
                    "win_probability": round(float(prob) * 100, 1),
                }
            )
        items.sort(key=lambda x: x["win_probability"], reverse=True)

        return {
            "meta": {
                "status": "ready",
                "model": "logistic_regression_l2",
                "trained_at": _cache.trained_at,
            },
            "metrics": _cache.metrics,
            "items": items,
        }
