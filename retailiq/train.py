import argparse
import os

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "TF_NUM_INTRAOP_THREADS", "TF_NUM_INTEROP_THREADS"):
    os.environ.setdefault(variable, "2")

from retailiq.etl import RETAIL, REVIEWS, SHOPPING, load_dataset  # noqa: E402
from retailiq.retention import rfm, train_churn  # noqa: E402
from retailiq.reviews import train_reviews  # noqa: E402
from retailiq.shopping_models import train_anomalies, train_segments, train_spending  # noqa: E402

CLASSICAL = {
    "segments": (SHOPPING, train_segments),
    "spending": (SHOPPING, train_spending),
    "anomalies": (SHOPPING, train_anomalies),
    "rfm": (RETAIL, rfm),
    "churn": (RETAIL, train_churn),
    "sentiment": (REVIEWS, train_reviews),
}
NEURAL = {"ann-spending": (SHOPPING, "spending"), "ann-churn": (RETAIL, "churn"), "sequence": (REVIEWS, "sentiment")}


def main():
    parser = argparse.ArgumentParser(description="Offline RetailIQ training")
    parser.add_argument("module", choices=[*CLASSICAL, *NEURAL, "core", "neural"])
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--learning-rate", type=float, default=0.001)
    args = parser.parse_args()
    if min(args.epochs, args.batch_size, args.learning_rate) <= 0:
        parser.error("epochs, batch size and learning rate must be positive")
    modules = CLASSICAL if args.module == "core" else NEURAL if args.module == "neural" else [args.module]
    for key in modules:
        print(f"Training {key}...", flush=True)
        if key in CLASSICAL:
            dataset, run = CLASSICAL[key]
            run(load_dataset(dataset))
        else:
            from retailiq.neural import train_sequence, train_tabular

            dataset, category = NEURAL[key]
            frame = load_dataset(dataset)
            options = args.epochs, args.batch_size, args.learning_rate
            if key == "sequence":
                train_sequence(frame, *options)
            else:
                train_tabular(frame, category, *options)
        print(f"Finished {key}", flush=True)


if __name__ == "__main__":
    main()
