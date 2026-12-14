import csv
import hashlib
import json
import os
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import psycopg
import pytest
from fastapi.testclient import TestClient
from sklearn.dummy import DummyRegressor
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import make_pipeline

from backend.app import main
from backend.app.store import Store
from retailiq.etl import SHOPPING, ingest, load_dataset, shopping_frame
from retailiq.evaluation import load_entry
from retailiq.paths import ROOT, write_json
from retailiq.retention import FEATURES, snapshot
from retailiq.reviews import normalize
from scripts.profile_shopping_snapshot import HEADERS


def raw_csv(path: Path, start=1):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(HEADERS)
        writer.writerow([start, 30, "Female", "Shirt", "Clothing", 50, "Oregon", "M", "Blue",
                         "Summer", "", "Yes", "Standard", "No", "No", 5, "Cash", "Annually"])
        writer.writerow([start + 1, 56, "Male", "Belt", "Accessories", 70, "Texas", "M", "White",
                         "Spring", 4.5, "No", "Express", "Yes", "Yes", 25, "PayPal", "Every 3 Months"])
    return path


def model_entry(root, dataset, release, category, model):
    path = root / f"{category}.joblib"
    joblib.dump(model, path)
    entry = {
        "id": f"{category}-sample", "category": category, "dataset_id": dataset,
        "release": release, "version": "sample", "split": "sample",
        "artifact": path.name, "artifact_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "details": {}, "metrics": {"mae": 2},
    }
    write_json(root / "registry" / f"{category}.json", entry)
    write_json(root / "results" / f"{category}.json", {"selected": entry["id"]})
    return entry


def test_shopping_etl_keeps_na_and_maps_source_spellings(tmp_path):
    source = raw_csv(tmp_path / "source.csv")
    audit = ingest(SHOPPING, source, tmp_path)
    data = load_dataset(SHOPPING, tmp_path)
    assert audit["unmapped_frequency_rows"] == 0
    assert data.purchase_frequency_days.tolist() == [365, 90]
    assert pd.isna(data.review_rating.iloc[0])
    assert data.age_group.astype(str).tolist() == ["25–34", "50–64"]
    assert hashlib.sha256(source.read_bytes()).hexdigest() == audit["raw_sha256"]


def test_duplicate_customer_with_conflicting_observations_is_rejected(tmp_path):
    source = raw_csv(tmp_path / "source.csv")
    source.write_text(source.read_text(encoding="utf-8").replace("\n2,56,", "\n1,56,"), encoding="utf-8")
    with pytest.raises(ValueError, match="unique customer IDs"):
        shopping_frame(source)


def test_snapshot_uses_half_open_observation_and_label_windows():
    rows = [
        (1, "a", "2011-01-01", "i1", 10.0),
        (2, "b", "2011-01-01", "i1", 20.0),
        (1, "c", "2011-03-01", "i2", 30.0),
        (2, "d", "2011-05-30", "i2", 40.0),
        (3, "e", "2011-03-01", "i3", 50.0),
    ]
    data = pd.DataFrame(rows, columns=["customer_id", "invoice_no", "invoice_date", "stock_code", "line_value_gbp"])
    data.invoice_date = pd.to_datetime(data.invoice_date)
    cohort = snapshot(data, "2011-03-01").set_index("customer_id")
    assert cohort.index.tolist() == [1, 2]
    assert cohort.target.tolist() == [0, 1]
    assert cohort.monetary_gbp.tolist() == [10, 20]
    assert cohort[FEATURES].notna().all().all()


def test_text_normalization_and_vectorization_preserve_negation():
    text = normalize("<p>I didn’t like it! Never again.</p> https://example.com")
    assert text == "i did not like it ! never again"
    model = make_pipeline(CountVectorizer(preprocessor=normalize, ngram_range=(1, 2)), MultinomialNB())
    model.fit(["not nice", "very nice", "not good", "very good"], ["negative", "positive", "negative", "positive"])
    assert "not good" in model[0].vocabulary_
    assert model.predict(["<b>Not good</b>"])[0] == "negative"


def test_portable_unicode_vocabulary_matches_fitted_vectorizer(tmp_path, monkeypatch):
    tf = pytest.importorskip("tensorflow")
    from retailiq import neural

    monkeypatch.setattr(neural, "ARTIFACTS", tmp_path)
    original = neural.text_vectorizer(tf)
    samples = tf.constant(["café très comfortable", "not très comfortable", "façade schon"])
    original.adapt(samples)
    manifest = neural.save_vocabulary(original)
    restored = load_entry(manifest, tmp_path)
    assert "très" in restored["vocabulary"]
    rebuilt = neural.text_vectorizer(tf, restored["vocabulary"])
    np.testing.assert_array_equal(original(samples).numpy(), rebuilt(samples).numpy())


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    data, artifacts = tmp_path / "processed", tmp_path / "artifacts"
    artifacts.mkdir()
    manifest = ingest(SHOPPING, raw_csv(tmp_path / "shop.csv"), data)
    model = DummyRegressor(strategy="constant", constant=56).fit(np.zeros((2, 5)), [55, 57])
    spending = model_entry(artifacts, SHOPPING, manifest["raw_sha256"], "spending", model)
    review = make_pipeline(CountVectorizer(preprocessor=normalize, ngram_range=(1, 2)), MultinomialNB())
    review.fit(["not good", "quite ordinary", "very good", "absolutely excellent"],
               ["negative", "neutral", "positive", "positive"])
    release = "e" * 64
    write_json(data / "womens_clothing_reviews.json", {
        "dataset_id": "womens_clothing_reviews", "raw_sha256": release, "processed_at": "2026-01-01T00:00:00",
    })
    model_entry(artifacts, "womens_clothing_reviews", release, "sentiment", review)
    monkeypatch.setattr(main, "RAW", tmp_path / "raw")
    return data, artifacts, spending


def test_model_checksum_and_missing_artifact(prepared):
    _, root, entry = prepared
    assert isinstance(load_entry(entry, root), DummyRegressor)
    (root / entry["artifact"]).write_bytes(b"unexpected contents")
    with pytest.raises(ValueError, match="checksum"):
        load_entry(entry, root)
    with pytest.raises(FileNotFoundError):
        load_entry({**entry, "artifact": "missing.joblib"}, root)


def test_api_analytics_spending_validation_and_sentiment(prepared):
    data, artifacts, _ = prepared
    with TestClient(main.create_app(lambda: Store(data, artifacts))) as client:
        assert client.get("/ready").status_code == 200
        assert client.get("/api/v1/analytics/overview").json()["revenue"] == 120
        assert client.get("/api/v1/customers?search=Belt").json()["total"] == 1
        assert client.get("/api/v1/customers/999").status_code == 404
        assert client.get("/api/v1/churn/results").status_code == 503
        payload = dict(age=35, gender="Female", location="Oregon", season="Summer", previous_purchases=5)
        assert client.post("/api/v1/spending/predict", json=payload).json()["amount"] == 56
        assert client.post("/api/v1/spending/predict", json={**payload, "season": "Wet"}).status_code == 422
        payload.pop("age")
        assert client.post("/api/v1/spending/predict", json=payload).status_code == 422
        assert client.post("/api/v1/sentiment/predict", json={"text": "Did not like it, not good."}).json()["sentiment"] == "negative"
        for value in ("", "   ", "a" * 4001, "<div></div>"):
            assert client.post("/api/v1/sentiment/predict", json={"text": value}).status_code == 422


def test_unavailable_datasets(prepared, tmp_path):
    with TestClient(main.create_app(lambda: Store(tmp_path / "empty", tmp_path / "new-artifacts"))) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 503
        assert not client.get("/api/v1/capabilities").json()["datasets"][SHOPPING]["available"]
        assert client.get("/api/v1/models").json() == []


def test_authenticated_upload_and_release_invalidation(prepared, monkeypatch, tmp_path):
    data, artifacts, _ = prepared
    monkeypatch.setenv("RETAILIQ_ADMIN_KEY", "test-only")
    valid = raw_csv(tmp_path / "replacement.csv", 20)
    with TestClient(main.create_app(lambda: Store(data, artifacts))) as client:
        headers = {"X-Admin-Key": "test-only"}
        assert client.post("/api/v1/data/upload", files={"file": ("x.csv", b"invalid")}).status_code == 403
        assert client.post("/api/v1/data/upload", headers=headers, files={"file": ("x.exe", b"invalid")}).status_code == 415
        assert client.post("/api/v1/data/upload", headers=headers, files={"file": ("x.csv", b"invalid")}).status_code == 422
        with valid.open("rb") as handle:
            result = client.post("/api/v1/data/upload", headers=headers, files={"file": ("replacement.csv", handle)})
        assert result.status_code == 201
        assert client.get("/api/v1/customers/20").status_code == 200
        assert not client.get("/api/v1/capabilities").json()["modules"]["spending"]
        assert len(client.get("/api/v1/data/history").json()) == 3


def test_sql_views_and_business_queries():
    url = os.getenv("DATABASE_URL")
    if not url:
        pytest.skip("PostgreSQL integration requires DATABASE_URL")
    with psycopg.connect(url.replace("postgresql+psycopg://", "postgresql://", 1), autocommit=True) as connection:
        assert connection.execute("SELECT to_regclass('bi.shopping_overview')").fetchone()[0] == "bi.shopping_overview"
        connection.execute("SELECT * FROM bi.retail_invoice_totals LIMIT 1").fetchall()
        connection.execute("SELECT * FROM bi.review_overview").fetchall()
        connection.execute("SELECT * FROM bi.segment_observations LIMIT 1").fetchall()
        connection.execute("SELECT * FROM bi.churn_scores LIMIT 1").fetchall()
        queries = (ROOT / "sql" / "queries" / "business.sql").read_text(encoding="utf-8")
        for query in queries.split(";"):
            if query.strip():
                connection.execute(query).fetchall()
        observed = connection.execute("SELECT revenue, customers, rated_records FROM bi.shopping_overview").fetchone()
        if observed:
            (data,) = connection.execute(
                "SELECT metadata FROM catalog.releases WHERE dataset_id = 'shopping_snapshot' AND current_release",
            ).fetchone()
            assert observed == (
                data["total_valid_purchase_amount_usd"], data["processed_rows"],
                data["rows"] - data["missing_by_column"]["Review Rating"]["count"],
            )


def test_local_report_can_be_read_if_built():
    path = ROOT / "artifacts" / "registry" / "churn-ann.json"
    if not path.is_file():
        pytest.skip("Local trained artifacts are optional for unit tests")
    entry = json.loads(path.read_text(encoding="utf-8"))
    assert entry["metrics"]["pr_auc"] > 0
