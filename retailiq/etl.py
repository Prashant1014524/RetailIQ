import argparse
import hashlib
import io
import re
from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZipFile

import pandas as pd

from retailiq.paths import PROCESSED, RAW, write_json
from scripts.profile_shopping_snapshot import profile

SHOPPING = "shopping_snapshot"
RETAIL = "online_retail_ii"
REVIEWS = "womens_clothing_reviews"
FREQUENCY_DAYS = {
    "weekly": 7, "fortnightly": 14, "bi-weekly": 14, "monthly": 30,
    "quarterly": 90, "every 3 months": 90, "annually": 365,
}
SOURCES = {
    SHOPPING: ("customer_shopping_behavior.csv", "https://github.com/ArshTiwari2004/customer-trends-data-analysis-SQL-Python-PowerBI/blob/c606faea65e2a825d1eb154335f3d5a9dcae209e/customer_shopping_behavior.csv"),
    RETAIL: ("online_retail_ii.zip", "https://archive.ics.uci.edu/dataset/502/online+retail+ii"),
    REVIEWS: ("womens_clothing_reviews.zip", "https://www.kaggle.com/datasets/nicapotato/womens-ecommerce-clothing-reviews"),
}


def column_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.casefold()).strip("_")


def shopping_frame(source: Path) -> tuple[pd.DataFrame, dict]:
    quality = profile(source)
    if quality["invalid_rows"]:
        raise ValueError("Shopping CSV has invalid records")
    frame = pd.read_csv(source, encoding="utf-8-sig", keep_default_na=False, na_values=[""])
    frame.columns = [column_name(name) for name in frame]
    frame = frame.drop_duplicates().copy()
    if frame.empty or frame.customer_id.duplicated().any():
        raise ValueError("Shopping CSV must contain unique customer IDs and at least one observation")
    for name in frame.select_dtypes(include=["object", "string"]):
        frame[name] = frame[name].str.strip()
    frame["review_rating"] = pd.to_numeric(frame.review_rating, errors="coerce")
    frame["age_group"] = pd.cut(
        frame.age, [-1, 24, 34, 49, 64, 120], labels=["Under 25", "25–34", "35–49", "50–64", "65+"],
    )
    frame["purchase_frequency_days"] = (
        frame.frequency_of_purchases.str.casefold().map(FREQUENCY_DAYS).astype("Int64")
    )
    quality["processed_rows"] = len(frame)
    quality["unmapped_frequency_rows"] = int(frame.purchase_frequency_days.isna().sum())
    return frame, quality


def archive_member(path: Path, extension: str) -> bytes:
    with ZipFile(path) as archive:
        (member,) = [item for item in archive.infolist() if item.filename.lower().endswith(extension)]
        if member.file_size > 160_000_000:
            raise ValueError("Archive member exceeds the supported size")
        return archive.read(member)


def read_retail(source: Path) -> tuple[pd.DataFrame, dict]:
    workbook = io.BytesIO(archive_member(source, ".xlsx")) if source.suffix == ".zip" else source
    chunks = []
    for sheet, frame in pd.read_excel(workbook, sheet_name=None).items():
        frame.columns = [column_name(str(name)) for name in frame]
        frame = frame.rename(columns={
            "invoice": "invoice_no", "invoiceno": "invoice_no", "stockcode": "stock_code",
            "invoicedate": "invoice_date", "price": "unit_price", "unitprice": "unit_price",
        })
        frame["source_sheet"] = sheet
        frame["source_row"] = frame.index + 2
        chunks.append(frame)
    frame = pd.concat(chunks, ignore_index=True)
    business_fields = ["invoice_no", "stock_code", "description", "quantity", "invoice_date",
                       "unit_price", "customer_id", "country"]
    frame["invoice_date"] = pd.to_datetime(frame.invoice_date, errors="coerce")
    frame["invoice_no"] = frame.invoice_no.astype("string").str.strip()
    frame["stock_code"] = frame.stock_code.astype("string").str.strip()
    frame["description"] = frame.description.astype("string").str.strip()
    frame["country"] = frame.country.astype("string").str.strip()
    frame["customer_id"] = pd.to_numeric(frame.customer_id, errors="coerce").astype("Int64")
    frame["quantity"] = pd.to_numeric(frame.quantity, errors="coerce")
    frame["unit_price"] = pd.to_numeric(frame.unit_price, errors="coerce")
    valid = frame[["invoice_no", "stock_code", "invoice_date", "quantity", "unit_price"]].notna().all(axis=1)
    valid &= frame.invoice_no.ne("") & frame.stock_code.ne("")
    valid &= frame.quantity.mod(1).eq(0) & frame.unit_price.abs().lt(1e12)
    clean = frame.loc[valid].drop_duplicates(subset=business_fields).copy()
    clean["quantity"] = clean.quantity.astype("int64")
    clean["cancellation"] = clean.invoice_no.str.upper().str.startswith("C")
    clean["eligible_purchase"] = ~clean.cancellation & clean.quantity.gt(0) & clean.unit_price.gt(0)
    clean["line_value_gbp"] = (clean.unit_price * clean.quantity).round(2)
    if clean.empty:
        raise ValueError("Transaction data has no valid invoice lines")
    return clean, {
        "rows": len(frame), "processed_rows": len(clean), "invalid_rows": int((~valid).sum()),
        "columns": len(business_fields),
        "exact_duplicate_rows": int(valid.sum()) - len(clean),
        "missing_by_column": {key: {"count": int(frame[key].isna().sum())} for key in business_fields},
        "eligible_purchase_rows": int(clean.eligible_purchase.sum()),
        "cancellation_rows": int(clean.cancellation.sum()),
        "first_invoice": clean.invoice_date.min().isoformat(),
        "last_invoice": clean.invoice_date.max().isoformat(),
        "limitations": [
            "Duplicate source lines are collapsed for this analytical release.",
            "Cancellations, nonpositive prices and nonpositive quantities are retained outside eligible sales.",
            "Customer histories use eligible sales with known source-local customer IDs.",
        ],
    }


def read_reviews(source: Path) -> tuple[pd.DataFrame, dict]:
    csv_file = io.BytesIO(archive_member(source, ".csv")) if source.suffix == ".zip" else source
    frame = pd.read_csv(csv_file)
    frame.columns = [column_name(name) for name in frame]
    frame["review_id"] = frame.index + 1
    rating = pd.to_numeric(frame.rating, errors="coerce")
    valid = rating.isin([1, 2, 3, 4, 5])
    clean = frame.loc[valid, ["review_id", "clothing_id", "title", "review_text", "rating"]].copy()
    clean["sentiment"] = clean.rating.map({1: "negative", 2: "negative", 3: "neutral", 4: "positive", 5: "positive"})
    return clean, {
        "rows": len(frame), "columns": len(frame.columns) - 1, "processed_rows": len(clean),
        "invalid_rows": int((~valid).sum()),
        "missing_by_column": {key: {"count": int(frame[key].isna().sum())} for key in ["review_text", "title", "rating"]},
        "exact_duplicate_rows": int(frame.drop(columns=["review_id", "unnamed_0"], errors="ignore").duplicated().sum()),
        "sentiment_by_rating": clean.sentiment.value_counts().to_dict(),
        "limitations": ["Rating-derived sentiment proxy", "No review timestamps or verified complaint labels"],
    }


READERS = {SHOPPING: shopping_frame, RETAIL: read_retail, REVIEWS: read_reviews}


def ingest(dataset: str, source: Path, destination: Path = PROCESSED, *, source_label: str | None = None) -> dict:
    frame, quality = READERS[dataset](source)
    with source.open("rb") as raw:
        checksum = hashlib.file_digest(raw, "sha256").hexdigest()
    quality.update(
        dataset_id=dataset, raw_sha256=checksum, source=source_label or SOURCES[dataset][1],
        processed_at=datetime.now(UTC).isoformat(), schema=list(frame.columns),
    )
    destination.mkdir(parents=True, exist_ok=True)
    # Isolate each processed release. Publish the manifest only when its parquet is complete.
    output = destination / f"{dataset}-{checksum[:16]}.parquet"
    temporary = output.with_suffix(f".{os_random_suffix()}.tmp")
    try:
        frame.to_parquet(temporary, index=False)
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    quality["processed_file"] = output.name
    write_json(destination / f"{dataset}.json", quality)
    return quality


def os_random_suffix() -> str:
    from uuid import uuid4

    return uuid4().hex


def load_dataset(dataset: str, directory: Path = PROCESSED) -> pd.DataFrame:
    import json

    manifest = directory / f"{dataset}.json"
    document = json.loads(manifest.read_text(encoding="utf-8"))
    return pd.read_parquet(directory / document["processed_file"])


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare RetailIQ datasets")
    parser.add_argument("dataset", choices=[*SOURCES, "all"])
    parser.add_argument("--source", type=Path)
    args = parser.parse_args()
    if args.source and args.dataset == "all":
        parser.error("--source requires one dataset")
    for key in SOURCES if args.dataset == "all" else [args.dataset]:
        result = ingest(key, args.source or RAW / SOURCES[key][0])
        print(f"{key}: {result['processed_rows']:,} processed rows", flush=True)


if __name__ == "__main__":
    main()
