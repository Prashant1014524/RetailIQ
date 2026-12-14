import csv
import hashlib
import io
import logging
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated, Literal

import pandas as pd
from fastapi import APIRouter, Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import StreamingResponse

from backend.app.schemas import (
    AnomalyInputs,
    ChurnInputs,
    ReviewStatus,
    SegmentInputs,
    SentimentInputs,
    SpendingInputs,
)
from backend.app.store import Store, read_document
from retailiq.analytics import breakdown, overview, records
from retailiq.etl import SHOPPING, SOURCES, ingest
from retailiq.paths import RAW, write_json
from retailiq.retention import FEATURES, score_risk
from retailiq.reviews import LABELS, normalize
from retailiq.shopping_models import ANOMALY_FEATURES, SEGMENT_FEATURES, SPEND_FEATURES

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s %(message)s")
router = APIRouter(prefix="/api/v1")


def state(request: Request) -> Store:
    return request.app.state.store


State = Annotated[Store, Depends(state)]


def admin(x_admin_key: Annotated[str | None, Header()] = None):
    configured = os.getenv("RETAILIQ_ADMIN_KEY")
    if not configured:
        raise HTTPException(503, "Administrative actions are disabled.")
    if not x_admin_key or not secrets.compare_digest(x_admin_key.encode(), configured.encode()):
        raise HTTPException(403, "Invalid administrative key.")


def page(rows, offset, limit):
    return {"items": rows[offset:offset + limit], "total": len(rows), "offset": offset, "limit": limit}


def availability(store, key):
    try:
        store.result(key)
        return True
    except HTTPException:
        return False


@router.get("/capabilities")
def capabilities(store: State):
    return {
        "datasets": {key: {"available": key in store.quality, "source": source} for key, (_, source) in SOURCES.items()},
        "modules": {"analytics": SHOPPING in store.frames, **{
            key: availability(store, key) for key in ("segments", "spending", "churn", "rfm", "anomalies", "sentiment")
        }, "complaint_classification": False},
        "admin_enabled": bool(os.getenv("RETAILIQ_ADMIN_KEY")),
    }


@router.get("/analytics/overview")
def executive(store: State):
    frame = store.shopping()
    return {
        "dataset_id": SHOPPING, **overview(frame),
        "categories": breakdown(frame, "category"), "seasons": breakdown(frame, "season"),
        "products": breakdown(frame, "item_purchased")[:8],
    }


@router.get("/analytics/demographics")
def demographics(store: State):
    frame = store.shopping()
    return {key: breakdown(frame, key) for key in (
        "age_group", "gender", "location", "subscription_status", "frequency_of_purchases", "payment_method", "shipping_type",
    )}


@router.get("/analytics/revenue")
def revenue(store: State, by: Literal["category", "season", "age_group", "location", "gender"] = "category"):
    return breakdown(store.shopping(), by)


@router.get("/analytics/products")
def products(store: State):
    return breakdown(store.shopping(), "item_purchased")


@router.get("/analytics/discounts")
def discounts(store: State):
    return breakdown(store.shopping(), "discount_applied")


def filtered_customers(frame, search, category):
    if search:
        match = (frame.customer_id.astype(str).str.contains(search, regex=False)
                 | frame.location.str.contains(search, regex=False, case=False)
                 | frame.item_purchased.str.contains(search, regex=False, case=False))
        frame = frame.loc[match]
    return frame.loc[frame.category.eq(category)] if category else frame


@router.get("/customers")
def customers(store: State, offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=250),
              search: str = Query("", max_length=80), category: str = Query("", max_length=80)):
    frame = filtered_customers(store.shopping(), search, category)
    return {"items": records(frame.iloc[offset:offset + limit]), "total": len(frame), "offset": offset, "limit": limit}


@router.get("/customers/export")
def export_customers(store: State, search: str = Query("", max_length=80), category: str = Query("", max_length=80)):
    frame = filtered_customers(store.shopping(), search, category).copy()
    # Prefix formula-like user-supplied text before opening CSV in a spreadsheet.
    for key in frame.select_dtypes(include=["object", "string", "category"]):
        frame[key] = frame[key].astype("string").map(
            lambda value: f"'{value}" if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")) else value,
        )
    buffer = io.StringIO()
    frame.to_csv(buffer, index=False, quoting=csv.QUOTE_MINIMAL)
    return StreamingResponse(iter([buffer.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="retailiq-customers.csv"'})


@router.get("/customers/{id}")
def customer(id: int, store: State):
    frame = store.shopping()
    match = frame.loc[frame.customer_id.eq(id)]
    if match.empty:
        raise HTTPException(404, "Customer not found.")
    return records(match)[0]


def checked_input(store, payload, features, categories=()):
    values = payload.model_dump(exclude={"model_id"})
    if categories:
        source = store.shopping()
        for field in categories:
            if values[field] not in source[field].dropna().unique():
                raise HTTPException(422, f"Unsupported value for {field}.")
    return pd.DataFrame([values], columns=features)


@router.get("/segments")
def segments(store: State):
    return store.result("segments")


@router.post("/segments/predict")
def segment_predict(payload: SegmentInputs, store: State):
    model, _ = store.model("segments-kmeans", "segments")
    inputs = checked_input(store, payload, SEGMENT_FEATURES, ["category"])
    label = int(model.predict(inputs)[0])
    return segment(label, store)


@router.get("/segments/{id}")
def segment(id: int, store: State):
    for item in store.result("segments")["profiles"]:
        if item["segment"] == id:
            return item
    raise HTTPException(404, "Segment not found.")


@router.get("/rfm")
def rfm_results(store: State):
    return store.result("rfm")


@router.get("/churn/results")
def churn_results(store: State, offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=250),
                  risk: Literal["High", "Elevated", "Lower", ""] = ""):
    result = store.result("churn")
    rows = [row for row in result["customers"] if not risk or row["risk"] == risk]
    return {**{key: value for key, value in result.items() if key != "customers"}, **page(rows, offset, limit)}


@router.post("/churn/predict")
def churn_predict(payload: ChurnInputs, store: State):
    id = payload.model_id or store.result("churn")["selected"]
    model, prep = store.model(id, "churn")
    inputs = checked_input(store, payload, FEATURES)
    if prep is not None:
        probability = float(model(prep.transform(inputs), training=False).numpy()[0, 0])
        impacts = {}
    else:
        probability = float(model.predict_proba(inputs)[0, 1])
        baseline = inputs.copy()
        impacts = {}
        scaler = model.steps[0][1]
        if getattr(scaler, "mean_", None) is not None:
            for field, mean in zip(FEATURES, scaler.mean_, strict=True):
                baseline[field] = float(mean)
                impacts[field] = round(probability - float(model.predict_proba(baseline)[0, 1]), 5)
                baseline[field] = inputs[field]
    return {"probability": probability, "risk": score_risk(probability), "model_id": id,
            "feature_perturbations": dict(sorted(impacts.items(), key=lambda item: -abs(item[1]))[:4]),
            "action": "Review purchase history before testing an outreach campaign."}


@router.get("/spending/options")
def spending_options(store: State):
    frame = store.shopping()
    return {name: sorted(frame[name].dropna().unique().tolist()) for name in SPEND_FEATURES if name not in ("age", "previous_purchases")}


@router.post("/spending/predict")
def spending_predict(payload: SpendingInputs, store: State):
    id = payload.model_id or store.result("spending")["selected"]
    model, prep = store.model(id, "spending")
    inputs = checked_input(store, payload, SPEND_FEATURES, ["gender", "location", "season"])
    amount = float(model(prep.transform(inputs), training=False).numpy()[0, 0]) if prep is not None else float(model.predict(inputs)[0])
    return {"amount": round(max(amount, 0), 2), "currency": "USD", "model_id": id,
            "test_metrics": store.registry[id]["metrics"]}


@router.get("/anomalies")
def anomalies(store: State, offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=250),
              method: Literal["isolation-forest", "local-outlier-factor", ""] = ""):
    result = store.result("anomalies")
    statuses = store.review_state()
    rows = [{**row, "status": statuses.get((row["customer_id"], row["method"]), "pending")}
            for row in result["flags"] if not method or row["method"] == method]
    return {**page(rows, offset, limit), "comparison": result["comparison"], "distribution": result["distribution"]}


@router.post("/anomalies/predict")
def anomaly_predict(payload: AnomalyInputs, store: State):
    id = payload.model_id or "anomalies-isolation-forest"
    model, _ = store.model(id, "anomalies")
    score = -float(model.decision_function(checked_input(store, payload, ANOMALY_FEATURES))[0])
    return {"score": score, "flagged": score > 0, "model_id": id}


@router.patch("/anomalies/{method}/{id}", dependencies=[Depends(admin)])
def update_anomaly(method: str, id: int, payload: ReviewStatus, store: State):
    with store.lock:
        if not any(row["customer_id"] == id and row["method"] == method for row in store.result("anomalies")["flags"]):
            raise HTTPException(404, "Anomaly record not found.")
        store.review_state(id, method, payload.status)
    return {"status": payload.status}


@router.post("/sentiment/predict")
def sentiment_predict(payload: SentimentInputs, store: State):
    id = payload.model_id or store.result("sentiment")["selected"]
    model, prep = store.model(id, "sentiment")
    text = normalize(payload.text)
    if id in {"sentiment-lstm", "sentiment-rnn"}:
        import tensorflow as tf

        inputs = tf.constant([text])
        scores = model(prep(inputs) if prep is not None else inputs, training=False).numpy()[0]
        return {"sentiment": LABELS[int(scores.argmax())], "model_id": id,
                "scores": dict(zip(LABELS, scores.tolist(), strict=True))}
    return {"sentiment": str(model.predict([text])[0]), "model_id": id}


@router.get("/sentiment/overview")
def sentiment_overview(store: State):
    return {key: value for key, value in store.result("sentiment").items() if key not in ("topics", "lda_topics")}


@router.get("/reviews/topics")
def topics(store: State, method: Literal["nmf", "lda"] = "nmf"):
    result = store.result("sentiment")
    if method == "lda" and "lda_topics" not in result:
        raise HTTPException(503, "Run review training to publish LDA topics.")
    return result["lda_topics" if method == "lda" else "topics"]


@router.post("/reviews/classify")
def complaints_unavailable(payload: SentimentInputs):
    raise HTTPException(503, "Complaint categories require verified labels. Review topics are available separately.")


@router.get("/models")
def models(store: State):
    return list(store.registry.values())


@router.get("/models/comparison")
def model_comparison(store: State):
    groups = {}
    for model in store.registry.values():
        key = (model["category"], model["dataset_id"], model["split"], model["release"])
        groups.setdefault(key, []).append(model)
    return [{"category": key[0], "dataset_id": key[1], "split": key[2], "release": key[3], "models": rows}
            for key, rows in groups.items()]


@router.get("/models/{id}/metrics")
def metrics(id: str, store: State):
    if id not in store.registry:
        raise HTTPException(404, "Model not found.")
    return store.registry[id]


@router.get("/data/quality")
def quality(store: State):
    return list(store.quality.values())


@router.get("/data/history")
def history(store: State):
    uploads = store.data / "history"
    current = list(store.quality.values())
    keys = {(item["dataset_id"], item["raw_sha256"]) for item in current}
    additional = []
    for path in uploads.glob("*.json"):
        item = read_document(path)
        if item and (item["dataset_id"], item["raw_sha256"]) not in keys:
            additional.append(item)
    return sorted(current + additional, key=lambda item: item["processed_at"], reverse=True)


@router.post("/data/upload", dependencies=[Depends(admin)], status_code=201)
def upload(store: State, file: Annotated[UploadFile, File()]):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(415, "Upload a compatible CSV.")
    content = file.file.read(5_000_001)
    if not content or len(content) > 5_000_000:
        raise HTTPException(413, "Upload between 1 byte and 5 MB.")
    raw_store = RAW / "uploads"
    raw_store.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=raw_store, suffix=".csv", delete=False) as candidate:
        candidate.write(content)
        temporary = Path(candidate.name)
    try:
        with store.lock:
            existing = store.quality.get(SHOPPING)
            if existing:
                write_json(store.data / "history" / f"{SHOPPING}-{existing['raw_sha256']}.json", existing)
            checksum = hashlib.sha256(content).hexdigest()
            destination = raw_store / f"{checksum}.csv"
            if destination.exists():
                result = ingest(SHOPPING, destination, store.data, source_label="Authenticated shopping CSV upload")
            else:
                temporary.replace(destination)
                try:
                    result = ingest(SHOPPING, destination, store.data, source_label="Authenticated shopping CSV upload")
                except (ValueError, csv.Error):
                    destination.unlink(missing_ok=True)
                    raise
            store.refresh()
    except (ValueError, UnicodeError, csv.Error):
        raise HTTPException(422, "CSV does not match the shopping snapshot schema or contains invalid records.") from None
    finally:
        temporary.unlink(missing_ok=True)
    return result


@router.get("/recommendations")
def recommendations(store: State):
    output = []
    if availability(store, "segments"):
        for item in store.result("segments")["profiles"]:
            output.append({
                "title": f"Review outreach for {item['name']}", "evidence": f"{item['customers']:,} customers; "
                f"{item['discount_share']:.0%} used a discount and {item['subscription_share']:.0%} subscribed.",
                "dataset_id": SHOPPING, "target": item["name"], "action": item["action"],
                "priority": "Medium", "limitations": "Exploratory segmentation of a simulated shopping snapshot.",
            })
    if availability(store, "churn"):
        item = store.result("churn")
        high = [row for row in item["customers"] if row["risk"] == "High"]
        if high:
            top = [row for row in high if row["monetary_gbp"] >= 1000]
            output.append({
                "title": "Review high-risk, high-value accounts", "evidence": f"{len(top):,} high-risk accounts "
                "historically spent at least GBP 1,000 during the observation window.",
                "dataset_id": "online_retail_ii", "target": "High predicted inactivity and GBP 1,000+",
                "action": item["action"], "priority": "High" if top else "Low",
                "limitations": "Archive-period scores measure 90-day purchase inactivity, not permanent departure.",
            })
    if availability(store, "anomalies"):
        item = store.result("anomalies")
        output.append({
            "title": "Review unusual shopping records", "evidence": f"{len(item['flags']):,} method-level flags.",
            "dataset_id": SHOPPING, "target": "Flagged shopping observations",
            "action": "Check data entry and the flagged features before escalating.", "priority": "Medium",
            "limitations": "Flags identify statistical deviations. No ground-truth fraud labels are available.",
        })
    if availability(store, "sentiment"):
        profiles = store.result("sentiment")["topics"]
        topic = max(profiles, key=lambda item: item["sentiment"].get("negative", 0))
        output.append({
            "title": "Read reviews in the largest negative theme",
            "evidence": f"{topic['sentiment'].get('negative', 0):,} low-rated reviews assigned to topic {topic['id']}.",
            "dataset_id": "womens_clothing_reviews", "target": ", ".join(topic["terms"][:4]),
            "action": "Read representative reviews and verify a recurring issue before assigning a product action.",
            "priority": "Medium", "limitations": "NMF themes are inferred, and ratings are proxy sentiment labels.",
        })
    return output


def create_app(store_factory=Store):
    @asynccontextmanager
    async def lifespan(app):
        store = store_factory()
        store.warm_classical()
        app.state.store = store
        yield

    app = FastAPI(title="RetailIQ API", version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware, allow_origins=os.getenv("RETAILIQ_CORS", "http://localhost:5173,http://127.0.0.1:5173").split(","),
        allow_methods=["GET", "POST", "PATCH"], allow_headers=["Content-Type", "X-Admin-Key"],
    )

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/ready")
    def ready(store: State):
        store.shopping()
        return {"status": "ready", "datasets": list(store.quality)}

    app.include_router(router)
    return app


app = create_app()
