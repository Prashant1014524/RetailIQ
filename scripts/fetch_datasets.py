import argparse
import hashlib
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

FILES = {
    "shopping_snapshot": (
        "customer_shopping_behavior.csv",
        "https://raw.githubusercontent.com/ArshTiwari2004/customer-trends-data-analysis-SQL-Python-PowerBI/c606faea65e2a825d1eb154335f3d5a9dcae209e/customer_shopping_behavior.csv",
        "d1f0b8e906cde9d909361ea28f08b0f33e74659ed4a42cd1d747fd9db2ffa701",
    ),
    "online_retail_ii": (
        "online_retail_ii.zip",
        "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip",
        "572e36277c2390fbfde10664750731e0a86f55e33470d91919085f0408e67bfb",
    ),
    "womens_clothing_reviews": (
        "womens_clothing_reviews.zip",
        "https://www.kaggle.com/api/v1/datasets/download/nicapotato/womens-ecommerce-clothing-reviews",
        "6c1046fecda157adb083485fae9e219d4f76de68d26904c01e4a39b8fa8b9ecf",
    ),
}


def checksum(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def fetch(root: Path, dataset: str):
    name, url, digest = FILES[dataset]
    destination = root / name
    if destination.is_file():
        if checksum(destination) != digest:
            raise ValueError(f"Unexpected SHA-256 for existing {name}")
        return
    root.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=root, delete=False) as file:
        temporary = Path(file.name)
    try:
        with urlopen(url, timeout=90) as response, temporary.open("wb") as output:
            shutil.copyfileobj(response, output)
        if checksum(temporary) != digest:
            raise ValueError(f"Download checksum mismatch for {name}")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Fetch original datasets and verify exact raw releases")
    parser.add_argument("dataset", choices=["all", *FILES])
    parser.add_argument("--directory", type=Path, default=Path(__file__).resolve().parents[1] / "data" / "raw")
    args = parser.parse_args()
    for key in FILES if args.dataset == "all" else [args.dataset]:
        fetch(args.directory, key)
        print(f"{key}: SHA-256 verified", flush=True)


if __name__ == "__main__":
    main()
