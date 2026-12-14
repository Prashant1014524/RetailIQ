import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier
from xgboost import XGBClassifier

from retailiq.analytics import records
from retailiq.etl import RETAIL
from retailiq.evaluation import SEED, class_metrics, fingerprint, save_candidate, timed
from retailiq.paths import ARTIFACTS, write_json

WINDOW = 180
HORIZON = 90
CUTOFFS = ["2010-06-01", "2010-09-01", "2010-12-01", "2011-04-01"]
FEATURES = ["recency_days", "frequency", "monetary_gbp", "average_order_gbp", "tenure_days",
            "product_diversity", "average_gap_days", "recent_invoice_share", "recent_spend_share"]


def eligible_orders(lines):
    return lines.loc[lines.eligible_purchase & lines.customer_id.notna()]


def snapshot(lines, cutoff, label=True):
    cutoff = pd.Timestamp(cutoff)
    start = cutoff - pd.Timedelta(days=WINDOW)
    observed = lines.loc[(lines.invoice_date >= start) & (lines.invoice_date < cutoff)]
    if observed.empty:
        raise ValueError("No eligible purchases in the observation window")
    order = observed.groupby(["customer_id", "invoice_no"], sort=False).agg(
        purchased_at=("invoice_date", "max"), amount=("line_value_gbp", "sum"),
    ).reset_index()
    grouped = order.groupby("customer_id")
    output = grouped.agg(last=("purchased_at", "max"), first=("purchased_at", "min"),
                         frequency=("invoice_no", "size"), monetary_gbp=("amount", "sum"),
                         average_order_gbp=("amount", "mean"))
    output["recency_days"] = (cutoff - output["last"]).dt.days
    output["tenure_days"] = (cutoff - output["first"]).dt.days
    output["product_diversity"] = observed.groupby("customer_id").stock_code.nunique()
    duration = (output["last"] - output["first"]).dt.total_seconds() / 86400
    output["average_gap_days"] = duration / (output.frequency - 1).clip(lower=1)
    recent = order.loc[order.purchased_at >= cutoff - pd.Timedelta(days=60)].groupby("customer_id")
    output["recent_invoice_share"] = recent.size().reindex(output.index, fill_value=0) / output.frequency
    output["recent_spend_share"] = recent.amount.sum().reindex(output.index, fill_value=0) / output.monetary_gbp
    if label:
        end = cutoff + pd.Timedelta(days=HORIZON)
        future_ids = lines.loc[(lines.invoice_date >= cutoff) & (lines.invoice_date < end), "customer_id"]
        output["target"] = (~output.index.isin(future_ids)).astype(int)
    output["cutoff"] = cutoff.date().isoformat()
    return output.drop(columns=["first", "last"]).reset_index()


def splits(frame):
    first_cutoff, *_, test_cutoff = map(pd.Timestamp, CUTOFFS)
    if (frame.invoice_date.min() > first_cutoff - pd.Timedelta(days=WINDOW)
            or frame.invoice_date.max() < pd.Timestamp(test_cutoff) + pd.Timedelta(days=HORIZON)):
        raise ValueError("Dataset does not cover full observation and label windows")
    lines = eligible_orders(frame)
    folds = [snapshot(lines, date) for date in CUTOFFS]
    split = fingerprint("180d observed, 90d inactive", [
        [cohort.cutoff.iloc[0], cohort.customer_id.tolist(), cohort.target.tolist()] for cohort in folds
    ])
    return folds, split


def score_risk(value):
    return "High" if value >= 0.70 else "Elevated" if value >= 0.45 else "Lower"


def train_churn(frame):
    folds, split = splits(frame)
    train = pd.concat(folds[:2], ignore_index=True)
    val, test = folds[2:]
    candidates = {
        "prior": [DummyClassifier(strategy="prior")],
        "logistic": [LogisticRegression(C=c, class_weight="balanced") for c in (0.1, 1.0)],
        "knn": [KNeighborsClassifier(n_neighbors=k) for k in (15, 35)],
        "decision-tree": [DecisionTreeClassifier(max_depth=d, class_weight="balanced", random_state=SEED) for d in (3, 7)],
        "random-forest": [RandomForestClassifier(max_depth=d, n_estimators=100, n_jobs=2, class_weight="balanced", random_state=SEED) for d in (4, 8)],
        "svm": [SVC(C=c, probability=True, class_weight="balanced", random_state=SEED) for c in (0.4, 1.0)],
        "gradient-boosting": [GradientBoostingClassifier(max_depth=d, random_state=SEED) for d in (1, 3)],
        "xgboost": [XGBClassifier(max_depth=d, n_estimators=100, n_jobs=2, random_state=SEED) for d in (2, 4)],
    }
    results = []
    for name, options in candidates.items():
        models = []
        for candidate in options:
            fitted = make_pipeline(StandardScaler(), candidate)
            # Forward validation uses only cohorts whose 90-day labels are already complete.
            scores = []
            for earlier, later in [(folds[:1], folds[1]), (folds[:2], val)]:
                history = pd.concat(earlier)
                fitted.fit(history[FEATURES], history.target)
                scores.append(float(average_precision_score(later.target, fitted.predict_proba(later[FEATURES])[:, 1])))
            models.append((float(np.mean(scores)), fitted, scores))
        _, model, cv = max(models, key=lambda result: result[0])
        _, elapsed = timed(model.fit, train[FEATURES], train.target)
        pv = model.predict_proba(val[FEATURES])[:, 1]
        ptest, latency = timed(model.predict_proba, test[FEATURES])
        ptest = ptest[:, 1]
        importance = permutation_importance(model, test[FEATURES], test.target, scoring="average_precision",
                                            n_repeats=3, random_state=SEED)
        estimator = model.steps[-1][1]
        details = {
            "validation_pr_auc": float(average_precision_score(val.target, pv)), "forward_cv_pr_auc": cv,
            "parameters": estimator.get_params(), "cutoffs": CUTOFFS,
            "feature_importance": dict(zip(FEATURES, importance.importances_mean.tolist(), strict=True)),
            "train_rows": len(train), "validation_rows": len(val), "test_rows": len(test),
            "test_positive_rate": float(test.target.mean()),
        }
        if name == "logistic":
            details["coefficients_scaled"] = dict(zip(FEATURES, estimator.coef_[0].tolist(), strict=True))
        entry = save_candidate("churn", name, RETAIL, split, model,
                               class_metrics(test.target, ptest >= 0.5, [0, 1], ptest), elapsed, latency, details)
        results.append((entry, model))
    best, model = max(results, key=lambda result: result[0]["details"]["validation_pr_auc"])
    score_cutoff = frame.invoice_date.max().normalize() + pd.Timedelta(days=1)
    current = snapshot(eligible_orders(frame), score_cutoff, label=False)
    current["probability"] = model.predict_proba(current[FEATURES])[:, 1]
    current["risk"] = current.probability.map(score_risk)
    write_json(ARTIFACTS / "results" / "churn.json", {
        "selected": best["id"], "as_of": score_cutoff.date().isoformat(),
        "observation_days": WINDOW, "future_days": HORIZON,
        "risk_distribution": current.risk.value_counts().to_dict(),
        "customers": records(current.sort_values("probability", ascending=False).round(5)),
        "action": "Review high-risk accounts with substantial recorded spend before testing an outreach campaign.",
    })


def rfm(frame):
    cutoff = frame.invoice_date.max().normalize() + pd.Timedelta(days=1)
    cohort = snapshot(eligible_orders(frame), cutoff, label=False)
    fields = ["recency_days", "frequency", "monetary_gbp"]
    for key, descending in zip(fields, [True, False, False], strict=True):
        percentile = cohort[key].rank(pct=True, ascending=not descending)
        cohort[f"{key}_score"] = np.ceil(percentile * 5).astype(int).clip(1, 5)
    recency, frequency, money = [cohort[f"{key}_score"] for key in fields]
    cohort["segment"] = np.select(
        [(recency >= 4) & (frequency >= 4) & (money >= 4), (recency <= 2) & (frequency >= 4),
         (recency <= 2) & (frequency <= 2), frequency >= 4, (recency >= 4) & (frequency <= 2), recency >= 3],
        ["Champions", "At risk", "Lost", "Loyal", "New", "Potential loyalists"],
        default="Occasional",
    )
    clusters = make_pipeline(StandardScaler(), KMeans(5, n_init=10, random_state=SEED))
    cluster_input = np.log1p(cohort[fields])
    labels, elapsed = timed(clusters.fit_predict, cluster_input)
    cohort["cluster"] = labels
    groups = cohort.groupby("segment").agg(customers=("customer_id", "size"),
                                           revenue_gbp=("monetary_gbp", "sum")).reset_index()
    from retailiq.shopping_models import cluster_scores

    metrics = cluster_scores(clusters[0].transform(cluster_input), labels)
    save_candidate("rfm", "kmeans", RETAIL, fingerprint(cutoff.isoformat(), cohort.customer_id.tolist()),
                   clusters, metrics, elapsed, 0, {"parameters": {"n_clusters": 5}})
    write_json(ARTIFACTS / "results" / "rfm.json", {
        "as_of": cutoff.date().isoformat(), "profiles": records(groups.round(2)),
        "cluster_cross_tab": records(pd.crosstab(cohort.segment, cohort.cluster).reset_index().rename(columns=str)),
    })
