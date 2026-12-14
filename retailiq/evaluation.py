import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import joblib
import numpy as np
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    classification_report,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_recall_curve,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)

from retailiq.paths import ARTIFACTS, PROCESSED, write_json

SEED = 42


def fingerprint(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, default=str, separators=(",", ":")).encode()).hexdigest()[:16]


def json_numbers(value):
    if isinstance(value, dict):
        return {str(key): json_numbers(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_numbers(item) for item in value]
    if isinstance(value, (np.integer, np.floating)):
        value = value.item()
    return None if isinstance(value, float) and not np.isfinite(value) else value


def regression_metrics(actual, prediction) -> dict:
    mse = mean_squared_error(actual, prediction)
    return {
        "mae": mean_absolute_error(actual, prediction), "mse": mse,
        "rmse": np.sqrt(mse), "r2": r2_score(actual, prediction),
    }


def class_metrics(actual, prediction, labels, probability=None) -> dict:
    binary = len(labels) == 2
    average = "binary" if binary else "macro"
    result = {
        "accuracy": accuracy_score(actual, prediction),
        "precision": precision_score(actual, prediction, average=average, zero_division=0),
        "recall": recall_score(actual, prediction, average=average, zero_division=0),
        "f1": f1_score(actual, prediction, average=average, zero_division=0),
        "confusion_matrix": confusion_matrix(actual, prediction, labels=labels).tolist(),
        "classification_report": classification_report(
            actual, prediction, labels=labels, output_dict=True, zero_division=0,
        ),
        "labels": list(labels),
    }
    if binary and probability is not None:
        fpr, tpr, _ = roc_curve(actual, probability)
        precision, recall, _ = precision_recall_curve(actual, probability)
        result.update(
            roc_auc=roc_auc_score(actual, probability),
            pr_auc=average_precision_score(actual, probability),
            brier=brier_score_loss(actual, probability),
            roc_curve=curve(fpr, tpr),
            precision_recall_curve=curve(recall, precision),
        )
    return result


def curve(x, y):
    indices = np.linspace(0, len(x) - 1, min(len(x), 150), dtype=int)
    return [[float(x[i]), float(y[i])] for i in indices]


def save_candidate(
    category: str, name: str, dataset: str, split: str, model, metrics: dict,
    fit_seconds: float, predict_seconds: float, details: dict | None = None,
    keras: bool = False,
) -> dict:
    run_id = f"{category}-{name}"
    version = uuid4().hex[:12]
    directory = ARTIFACTS / "models" / run_id
    directory.mkdir(parents=True, exist_ok=True)
    artifact = directory / f"{version}{'.keras' if keras else '.joblib'}"
    if keras:
        model.save(artifact)
    else:
        joblib.dump(model, artifact, compress=3)
    with artifact.open("rb") as file:
        checksum = hashlib.file_digest(file, "sha256").hexdigest()
    release = json.loads((PROCESSED / f"{dataset}.json").read_text(encoding="utf-8"))["raw_sha256"]
    entry = {
        "id": run_id, "algorithm": name, "category": category, "dataset_id": dataset,
        "release": release,
        "split": split, "version": version, "trained_at": datetime.now(UTC).isoformat(),
        "fit_seconds": fit_seconds, "prediction_seconds": predict_seconds,
        "artifact": artifact.relative_to(ARTIFACTS).as_posix(), "artifact_sha256": checksum,
        "metrics": metrics, "details": details or {},
    }
    entry = json_numbers(entry)
    write_json(ARTIFACTS / "registry" / f"{run_id}.json", entry)
    return entry


def load_entry(entry: dict, root: Path = ARTIFACTS):
    artifact = (root / entry["artifact"]).resolve()
    if not artifact.is_relative_to(root.resolve()):
        raise ValueError("Invalid artifact path")
    with artifact.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    if digest != entry["artifact_sha256"]:
        raise ValueError("Artifact checksum mismatch")
    if artifact.suffix == ".json":
        return json.loads(artifact.read_text(encoding="utf-8"))
    if artifact.suffix == ".keras":
        import tensorflow as tf

        return tf.keras.models.load_model(artifact, compile=False, safe_mode=True)
    return joblib.load(artifact)


def timed(function, *args, **kwargs):
    start = perf_counter()
    result = function(*args, **kwargs)
    return result, perf_counter() - start
