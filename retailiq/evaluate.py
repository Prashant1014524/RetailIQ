import argparse
import json
from pathlib import Path

from retailiq.paths import ARTIFACTS, ROOT, write_json


def published_metrics(artifacts: Path) -> list[dict]:
    summaries = []
    for path in sorted((artifacts / "registry").glob("*.json")):
        item = json.loads(path.read_text(encoding="utf-8"))
        summaries.append({
            **{key: item[key] for key in (
                "id", "algorithm", "category", "dataset_id", "release", "split", "version",
                "trained_at", "fit_seconds", "prediction_seconds", "artifact",
            )},
            "metrics": {key: value for key, value in item["metrics"].items() if isinstance(value, (int, float))},
            "parameters": item["details"].get("parameters", {}),
        })
    return summaries


def main():
    parser = argparse.ArgumentParser(description="Export measured offline evaluation metrics")
    parser.add_argument("--output", type=Path, default=ROOT / "reports" / "model_evaluation.json")
    args = parser.parse_args()
    results = published_metrics(ARTIFACTS)
    if not results:
        parser.error("No experiments are available. Train a module first.")
    write_json(args.output, results)
    print(f"Exported {len(results)} experiment summaries to {args.output}")


if __name__ == "__main__":
    main()
