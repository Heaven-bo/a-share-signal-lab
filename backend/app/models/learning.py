"""Chronological experiments. No model objects or training are loaded by HTTP reads."""

from dataclasses import dataclass

import numpy as np
from scipy.stats import rankdata
from sklearn.ensemble import IsolationForest
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from app.models.factors import CORE, HORIZON, LOOKBACK, NAMES, features, outcome

VERSION = "eod-1.0"
TASKS = ("early", "trend", "risk")
SEED = 150
PER_DAY = 200
PARAMS = dict(
    objective="binary",
    learning_rate=0.055,
    num_leaves=12,
    min_data_in_leaf=32,
    lambda_l2=3.0,
    seed=SEED,
    num_threads=1,
    verbosity=-1,
    deterministic=True,
    force_col_wise=True,
)


@dataclass
class Sample:
    dates: np.ndarray
    x: np.ndarray
    outcomes: np.ndarray
    today: np.ndarray
    stocks: np.ndarray


def samples(c, p):
    xs, ys, dates = [], [], []
    last = len(p.days) - 1
    for i in range(max(20, last - LOOKBACK), last - HORIZON + 1):
        future = outcome(p, i)
        if future is None:
            continue
        x, valid = features(c, p, i)
        # Sampling is independent of returns and performed before label exclusions.
        ids = np.flatnonzero(valid)
        if len(ids) > PER_DAY:
            rng = np.random.default_rng(int(p.days[i].replace("-", "")))
            ids = rng.choice(ids, PER_DAY, replace=False)
        ids = ids[np.isfinite(future[0][ids])]
        if len(ids):
            xs.append(x[ids])
            ys.append(np.column_stack(future)[ids])
            dates.extend([i] * len(ids))
    x, valid = features(c, p, last)
    return Sample(
        np.asarray(dates, dtype=int),
        np.vstack(xs) if xs else np.empty((0, len(NAMES))),
        np.vstack(ys) if ys else np.empty((0, 3)),
        x[valid],
        np.flatnonzero(valid),
    )


def cohort(x, task):
    if task == "early":
        return (x[:, 0] >= -2) & (x[:, 0] < 4)
    if task == "trend":
        return x[:, 0] >= 4
    return np.ones(len(x), dtype=bool)


def label(y, task):
    return y[:, 2] <= -5 if task == "risk" else y[:, 1] >= 3


def splits(dates):
    days = np.unique(dates)
    if len(days) < 20:
        return
    for _, part in TimeSeriesSplit(n_splits=5).split(days):
        first, last = days[part[0]], days[part[-1]]
        yield np.flatnonzero(dates + HORIZON < first), np.flatnonzero((dates >= first) & (dates <= last))


def percentile(scores):
    return (rankdata(scores, method="average") - 0.5) * 100 / len(scores)


def fit(x, y):
    import lightgbm as lgb

    linear = make_pipeline(
        SimpleImputer(strategy="median", keep_empty_features=True),
        StandardScaler(),
        LogisticRegression(max_iter=600, class_weight="balanced"),
    )
    linear.fit(x, y)
    booster = lgb.train(PARAMS, lgb.Dataset(x, label=y.astype(int)), num_boost_round=55)
    return linear, booster


def validate(x, y, dates, days):
    folds = []
    for train, test in splits(dates):
        if len(train) < 80 or len(np.unique(y[train])) < 2 or len(np.unique(y[test])) < 2:
            continue
        lr, tree = fit(x[train], y[train])
        prob = tree.predict(x[test], num_threads=1)
        linear = lr.predict_proba(x[test])[:, 1]
        base, top = [], []
        for d in np.unique(dates[test]):
            group = dates[test] == d
            high = percentile(prob[group]) >= 80
            if high.any():
                base.append(y[test][group].mean())
                top.append(y[test][group][high].mean())
        folds.append(
            dict(
                start=days[dates[test].min()],
                end=days[dates[test].max()],
                labelEnd=days[dates[train].max() + HORIZON],
                n=len(test),
                auc=round(float(roc_auc_score(y[test], prob)), 4),
                lr=round(float(roc_auc_score(y[test], linear)), 4),
                lift=round(100 * float(np.mean(top) - np.mean(base)), 2) if top else None,
            )
        )
    return folds


def clean_number(value):
    return round(float(value), 5) if np.isfinite(value) else None


def train(s, days):
    reports, models, estimates = {}, {}, {}
    for task in TASKS:
        mask = cohort(s.x, task)
        x, dates = s.x[mask], s.dates[mask]
        y = label(s.outcomes[mask], task)
        info = reports[task] = dict(samples=len(x), days=len(np.unique(dates)), folds=[], status="waiting")
        if len(x) < 200 or info["days"] < 20 or min(y.sum(), (~y).sum()) < 20:
            continue
        folds = info["folds"] = validate(x, y, dates, days)
        if len(folds) < 3:
            continue
        lr, tree = fit(x, y)
        info.update(
            status="research",
            positive=round(float(y.mean()) * 100, 2),
            auc=round(float(np.mean([f["auc"] for f in folds])), 4),
            lr=round(float(np.mean([f["lr"] for f in folds])), 4),
        )
        gain = tree.feature_importance(importance_type="gain")
        info["drivers"] = [NAMES[k] for k in np.argsort(-gain)[:5] if gain[k] > 0]
        imp, scaler, clf = [obj for _, obj in lr.steps]
        models[task] = dict(
            tree=tree.model_to_string(),
            median=imp.statistics_.tolist(),
            mean=scaler.mean_.tolist(),
            scale=scaler.scale_.tolist(),
            weights=clf.coef_[0].tolist(),
            bias=float(clf.intercept_[0]),
        )
        ids = np.flatnonzero(cohort(s.today, task))
        if not len(ids):
            continue
        current = s.today[ids]
        local = tree.predict(current, pred_contrib=True, num_threads=1)[:, :-1]
        estimates[task] = (
            ids,
            percentile(tree.predict(current, num_threads=1)),
            percentile(lr.predict_proba(current)[:, 1]),
            local,
        )

    reports["odd"] = dict(samples=len(s.x), days=len(np.unique(s.dates)), folds=[], status="waiting")
    if len(s.x) >= 200 and reports["odd"]["days"] >= 20 and len(s.today):
        # Avoid labelling the start of minute-data collection as a market anomaly.
        fill = SimpleImputer(strategy="median", keep_empty_features=True)
        daily = fill.fit_transform(s.x[:, :CORE])
        forest = IsolationForest(n_estimators=64, max_samples=256, random_state=SEED, n_jobs=1)
        forest.fit(daily)
        scores = -forest.score_samples(fill.transform(s.today[:, :CORE]))
        estimates["odd"] = (np.arange(len(scores)), percentile(scores), None, None)
        reports["odd"]["status"] = "research"
        models["odd"] = dict(
            median=fill.statistics_.tolist(),
            size=forest.max_samples_,
            trees=[
                {
                    k: getattr(t.tree_, k).tolist()
                    for k in ("children_left", "children_right", "feature", "threshold", "n_node_samples")
                }
                for t in forest.estimators_
            ],
        )
    return reports, models, estimates
