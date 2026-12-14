import json
import logging
import sqlite3
from contextlib import closing
from pathlib import Path
from threading import RLock

from fastapi import HTTPException

from retailiq.etl import SHOPPING, SOURCES, load_dataset
from retailiq.evaluation import load_entry
from retailiq.paths import ARTIFACTS, PROCESSED

log = logging.getLogger("retailiq")


def read_document(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


class Store:
    def __init__(self, data=PROCESSED, artifacts=ARTIFACTS):
        self.data = data
        self.artifacts = artifacts
        self.lock = RLock()
        self.frames = {}
        self.quality = {}
        self.registry = {}
        self.models = {}
        self.refresh()

    def refresh(self):
        with self.lock:
            quality = {key: value for key in SOURCES if (value := read_document(self.data / f"{key}.json"))}
            frames = {}
            if SHOPPING in quality:
                frames[SHOPPING] = load_dataset(SHOPPING, self.data)
            registry = {}
            for path in (self.artifacts / "registry").glob("*.json"):
                entry = read_document(path)
                if not entry:
                    continue
                source = quality.get(entry["dataset_id"], {})
                if source.get("raw_sha256") == entry.get("release"):
                    registry[entry["id"]] = entry
            self.quality, self.frames, self.registry = quality, frames, registry
            self.models = {}

    def shopping(self):
        if SHOPPING not in self.frames:
            raise HTTPException(503, "Ingest the shopping snapshot to enable this feature.")
        return self.frames[SHOPPING]

    def result(self, key):
        with self.lock:
            result = read_document(self.artifacts / "results" / f"{key}.json")
            entry = self.registry.get(result.get("selected", f"{key}-kmeans") if result else "")
            if key == "anomalies":
                entry = self.registry.get("anomalies-isolation-forest")
            if not result or entry is None:
                raise HTTPException(503, f"{key.title()} results require training on the active dataset release.")
            return result

    def model(self, id, category):
        with self.lock:
            candidate = self.registry.get(id)
            if candidate is None or candidate["category"] != category or candidate["details"].get("inference_supported") is False:
                raise HTTPException(503, "Requested model is unavailable for this dataset release.")
            if id not in self.models:
                try:
                    model = load_entry(candidate, self.artifacts)
                    definition = candidate["details"].get("preprocessor")
                    prep = load_entry(definition, self.artifacts) if definition else None
                    if category == "sentiment" and isinstance(prep, dict):
                        import tensorflow as tf

                        from retailiq.neural import text_vectorizer

                        prep = text_vectorizer(tf, prep["vocabulary"])
                except (OSError, ImportError, ValueError, EOFError):
                    log.exception("Artifact load failed for %s", id)
                    raise HTTPException(503, "A compatible artifact is required.") from None
                self.models[id] = model, prep
            return self.models[id]

    def warm_classical(self):
        for category, id in [("segments", "segments-kmeans"), ("anomalies", "anomalies-isolation-forest"),
                             ("churn", None), ("spending", None), ("sentiment", None)]:
            try:
                self.model(id or self.result(category)["selected"], category)
            except HTTPException:
                continue

    def review_state(self, customer_id=None, method=None, status=None):
        self.artifacts.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.artifacts / "review_state.sqlite")) as connection, connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS anomaly_review (version TEXT, customer_id INTEGER, method TEXT, "
                "status TEXT NOT NULL, PRIMARY KEY (version, customer_id, method))",
            )
            versions = {key: value["version"] for key, value in self.registry.items() if key.startswith("anomalies-")}
            if status is not None:
                version = versions[f"anomalies-{method}"]
                connection.execute(
                    "INSERT INTO anomaly_review VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(version, customer_id, method) DO UPDATE SET status=excluded.status",
                    (version, customer_id, method, status),
                )
            return {(id, detection): state for version, id, detection, state in connection.execute(
                "SELECT version, customer_id, method, status FROM anomaly_review",
            ) if versions.get(f"anomalies-{detection}") == version}
