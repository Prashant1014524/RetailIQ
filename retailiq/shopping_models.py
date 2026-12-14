import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN, AgglomerativeClustering, KMeans
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import PCA
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import GradientBoostingRegressor, IsolationForest, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Lasso, LinearRegression, Ridge
from sklearn.metrics import adjusted_rand_score, davies_bouldin_score, silhouette_score
from sklearn.model_selection import GridSearchCV, KFold, train_test_split
from sklearn.neighbors import LocalOutlierFactor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeRegressor
from xgboost import XGBRegressor

from retailiq.analytics import records
from retailiq.etl import SHOPPING
from retailiq.evaluation import SEED, fingerprint, regression_metrics, save_candidate, timed
from retailiq.paths import ARTIFACTS, write_json

SPEND_NUM = ["age", "previous_purchases"]
SPEND_CAT = ["gender", "location", "season"]
SPEND_FEATURES = SPEND_NUM + SPEND_CAT
SEGMENT_NUM = ["purchase_amount_usd", "previous_purchases", "purchase_frequency_days", "review_rating"]
SEGMENT_CAT = ["discount_applied", "subscription_status", "category"]
SEGMENT_FEATURES = SEGMENT_NUM + SEGMENT_CAT
ANOMALY_FEATURES = ["purchase_amount_usd", "previous_purchases", "purchase_frequency_days"]


def preprocessor(numeric, categorical):
    return ColumnTransformer([
        ("numeric", Pipeline([("fill", SimpleImputer(strategy="median", keep_empty_features=True)),
                              ("scale", StandardScaler())]), numeric),
        ("category", Pipeline([("fill", SimpleImputer(strategy="most_frequent", keep_empty_features=True)),
                               ("encode", OneHotEncoder(handle_unknown="ignore", sparse_output=False))]), categorical),
    ])


def spend_split(frame):
    train, holdout = train_test_split(frame.sort_values("customer_id"), test_size=0.30, random_state=SEED)
    validation, test = train_test_split(holdout, test_size=0.5, random_state=SEED)
    split = fingerprint("observed USD purchase", train.customer_id.tolist(),
                        validation.customer_id.tolist(), test.customer_id.tolist())
    return train, validation, test, split


def train_spending(frame):
    train, validation, test, split = spend_split(frame)
    options = {
        "median": (DummyRegressor(strategy="median"), {}),
        "linear": (LinearRegression(), {}),
        "ridge": (Ridge(), {"model__alpha": [1, 10, 100]}),
        "lasso": (Lasso(max_iter=5000), {"model__alpha": [0.01, 0.1, 1]}),
        "decision-tree": (DecisionTreeRegressor(random_state=SEED), {"model__max_depth": [2, 5, 10]}),
        "random-forest": (RandomForestRegressor(n_estimators=100, random_state=SEED, n_jobs=2),
                          {"model__max_depth": [3, 8]}),
        "gradient-boosting": (GradientBoostingRegressor(random_state=SEED), {"model__max_depth": [1, 3]}),
        "xgboost": (XGBRegressor(n_estimators=100, random_state=SEED, n_jobs=2),
                    {"model__max_depth": [2, 4]}),
    }
    scored = []
    for name, (estimator, grid) in options.items():
        model = Pipeline([("preprocess", preprocessor(SPEND_NUM, SPEND_CAT)), ("model", estimator)])
        search = GridSearchCV(model, grid, cv=KFold(3, shuffle=True, random_state=SEED),
                              scoring="neg_mean_absolute_error")
        _, elapsed = timed(search.fit, train[SPEND_FEATURES], train.purchase_amount_usd)
        best = search.best_estimator_
        val_metrics = regression_metrics(validation.purchase_amount_usd, best.predict(validation[SPEND_FEATURES]))
        predictions, latency = timed(best.predict, test[SPEND_FEATURES])
        importance = permutation_importance(best, test[SPEND_FEATURES], test.purchase_amount_usd,
                                            scoring="neg_mean_absolute_error", n_repeats=3, random_state=SEED)
        actual = test.purchase_amount_usd.to_numpy()
        entry = save_candidate("spending", name, SHOPPING, split, best,
                               regression_metrics(actual, predictions), elapsed, latency, {
            "parameters": search.best_params_ or estimator.get_params(),
            "validation": val_metrics, "train_cv_mae": -search.best_score_,
            "feature_importance": dict(zip(SPEND_FEATURES, importance.importances_mean.tolist(), strict=True)),
            "actual_predicted": np.column_stack([actual, predictions]).tolist(),
            "train_rows": len(train), "validation_rows": len(validation), "test_rows": len(test),
        })
        scored.append(entry)
    best = min(scored, key=lambda entry: entry["details"]["validation"]["mae"])
    write_json(ARTIFACTS / "results" / "spending.json", {"selected": best["id"]})


def cluster_scores(data, labels):
    keep = labels != -1
    count = len(set(labels[keep]))
    metrics = {"clusters": count, "noise_share": float((~keep).mean())}
    if 1 < count < keep.sum():
        metrics.update(silhouette=float(silhouette_score(data[keep], labels[keep], sample_size=min(1400, keep.sum()),
                                                         random_state=SEED)),
                       davies_bouldin=float(davies_bouldin_score(data[keep], labels[keep])))
    return metrics


def train_segments(frame):
    prep = preprocessor(SEGMENT_NUM, SEGMENT_CAT)
    data = prep.fit_transform(frame[SEGMENT_FEATURES])
    exploratory = []
    candidates = []
    rng = np.random.default_rng(SEED)
    # Refit on a subsample and compare assignments against the full-data fit.
    subsample = rng.choice(len(data), size=int(len(data) * 0.8), replace=False)
    for k in range(2, min(9, len(data))):
        model = KMeans(k, n_init=10, random_state=SEED)
        labels, elapsed = timed(model.fit_predict, data)
        alternate = KMeans(k, n_init=10, random_state=SEED + 1).fit(data[subsample])
        metrics = cluster_scores(data, labels) | {
            "inertia": model.inertia_, "stability_ari": adjusted_rand_score(labels, alternate.predict(data)),
            "smallest_cluster_share": float(np.bincount(labels).min() / len(labels)),
        }
        exploratory.append({"algorithm": f"kmeans-{k}", **metrics})
        candidates.append((model, metrics, elapsed))
    for name, model in [("hierarchical", AgglomerativeClustering(4)), ("dbscan", DBSCAN(eps=1.25, min_samples=15))]:
        labels, elapsed = timed(model.fit_predict, data)
        metrics = cluster_scores(data, labels)
        exploratory.append({"algorithm": name, **metrics})
        save_candidate("segments", name, SHOPPING, fingerprint(frame.customer_id.tolist()), model, metrics,
                       elapsed, 0, {"parameters": model.get_params(), "inference_supported": False})
    eligible = [row for row in candidates if row[1]["smallest_cluster_share"] >= 0.05] or candidates
    best, metrics, elapsed = max(eligible, key=lambda row: row[1]["silhouette"] + 0.1 * row[1]["stability_ari"])
    model = Pipeline([("preprocess", prep), ("model", best)])
    labels, latency = timed(model.predict, frame[SEGMENT_FEATURES])
    profiles = frame.assign(segment=labels).groupby("segment").agg(
        customers=("customer_id", "size"), average_spend=("purchase_amount_usd", "mean"),
        previous_purchases=("previous_purchases", "mean"), frequency_days=("purchase_frequency_days", "mean"),
        discount_share=("discount_applied", lambda s: s.eq("Yes").mean()),
        subscription_share=("subscription_status", lambda s: s.eq("Yes").mean()),
        revenue=("purchase_amount_usd", "sum"),
    )
    profiles["revenue_share"] = profiles.revenue / profiles.revenue.sum()
    def describe(row):
        if row.discount_share >= 0.65:
            return "Discount-oriented", "Test targeted promotions against a holdout."
        if row.subscription_share >= 0.6:
            return "Subscription-oriented", "Test a loyalty benefit with a randomized holdout."
        if pd.notna(row.frequency_days) and row.frequency_days >= 180:
            return "Longer-interval shoppers", "Test less frequent outreach around the reported purchase cadence."
        if pd.notna(row.frequency_days) and row.frequency_days <= 90:
            return "Shorter-interval shoppers", "Test category messages between reported shopping intervals."
        return "Mixed purchasing behavior", "Review the profile before testing a segment-specific campaign."

    descriptions = [describe(row) for _, row in profiles.iterrows()]
    profiles["name"] = [f"{name} · {index + 1}" for index, (name, _) in enumerate(descriptions)]
    profiles["action"] = [action for _, action in descriptions]
    coordinate = PCA(n_components=2, random_state=SEED).fit_transform(data)
    projection = pd.DataFrame({"x": coordinate[:, 0], "y": coordinate[:, 1], "segment": labels})
    save_candidate("segments", "kmeans", SHOPPING, fingerprint(frame.customer_id.tolist()), model, metrics,
                   elapsed, latency, {"parameters": best.get_params(), "candidates": exploratory})
    write_json(ARTIFACTS / "results" / "segments.json", {
        "profiles": records(profiles.reset_index().round(4)),
        "pca": records(projection.sample(min(850, len(frame)), random_state=SEED).round(4)),
        "comparison": exploratory,
    })


def train_anomalies(frame):
    prep = Pipeline([("fill", SimpleImputer(strategy="median", keep_empty_features=True)), ("scale", StandardScaler())])
    data = prep.fit_transform(frame[ANOMALY_FEATURES])
    ensemble = {
        "isolation-forest": IsolationForest(contamination=0.025, random_state=SEED, n_jobs=2),
        "local-outlier-factor": LocalOutlierFactor(contamination=0.025, novelty=True),
    }
    reports = []
    comparison = []
    for name, candidate in ensemble.items():
        _, elapsed = timed(candidate.fit, data)
        decision, latency = timed(candidate.decision_function, data)
        # LOF exposes in-sample scores separately from its novelty scoring path.
        if name == "local-outlier-factor":
            decision = candidate.negative_outlier_factor_ - candidate.offset_
        scores = -decision
        flagged = scores > 0
        model = Pipeline([("preprocess", prep), ("model", candidate)])
        metrics = {"flagged": int(flagged.sum()), "flagged_share": float(flagged.mean())}
        comparison.append({"method": name, **metrics})
        save_candidate("anomalies", name, SHOPPING, fingerprint(frame.customer_id.tolist()), model,
                       metrics, elapsed, latency, {"parameters": candidate.get_params()})
        subset = frame.loc[flagged, ["customer_id", *ANOMALY_FEATURES]].copy()
        subset["score"] = scores[flagged]
        subset["method"] = name
        subset["unusual_feature"] = np.asarray(ANOMALY_FEATURES)[np.argmax(np.abs(data[flagged]), axis=1)]
        reports.extend(records(subset.round(5)))
    q1, q3 = np.quantile(data, [0.25, 0.75], axis=0)
    for name, mask in [
        ("z-score", (np.abs(data) > 3).any(axis=1)),
        ("iqr", ((data < q1 - 1.5 * (q3 - q1)) | (data > q3 + 1.5 * (q3 - q1))).any(axis=1)),
    ]:
        comparison.append({"method": name, "flagged": int(mask.sum()), "flagged_share": float(mask.mean())})
    write_json(ARTIFACTS / "results" / "anomalies.json", {
        "flags": sorted(reports, key=lambda row: (row["method"], -row["score"])),
        "comparison": comparison,
        "distribution": records(pd.DataFrame(np.histogram(scores, bins=18)[0], columns=["count"]).assign(
            score=np.histogram_bin_edges(scores, bins=18)[:-1],
        ).round(5)),
    })
