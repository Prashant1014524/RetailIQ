"""Measure the quality of a raw shopping snapshot without changing it."""

import argparse
import csv
import hashlib
import io
import json
import math
from collections import Counter
from pathlib import Path
from statistics import mean, median, quantiles

HEADERS = (
    "Customer ID", "Age", "Gender", "Item Purchased", "Category",
    "Purchase Amount (USD)", "Location", "Size", "Color", "Season",
    "Review Rating", "Subscription Status", "Shipping Type", "Discount Applied",
    "Promo Code Used", "Previous Purchases", "Payment Method", "Frequency of Purchases",
)
NUMERICAL = ("Age", "Purchase Amount (USD)", "Review Rating", "Previous Purchases")
FLAGS = ("Subscription Status", "Discount Applied", "Promo Code Used")


def number(text: str, *, integer: bool = False) -> int | float | None:
    try:
        value = int(text) if integer else float(text)
    except (ValueError, OverflowError):
        return None
    return value if integer or math.isfinite(value) else None


def summarize(values: list[int | float]) -> dict:
    if not values:
        return {"count": 0}
    q1, _, q3 = quantiles(values, n=4, method="inclusive") if len(values) > 1 else values * 3
    margin = 1.5 * (q3 - q1)
    return {
        "count": len(values),
        "min": min(values),
        "max": max(values),
        "mean": round(mean(values), 4),
        "median": median(values),
        "q1": q1,
        "q3": q3,
        "iqr_flags": sum(v < q1 - margin or v > q3 + margin for v in values),
    }


def profile(source: Path) -> dict:
    raw = source.read_bytes()
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    header = next(reader, [])
    if len(header) != len(HEADERS) or set(header) != set(HEADERS):
        raise ValueError("Expected the 18 named shopping snapshot columns")

    missing = Counter(dict.fromkeys(HEADERS, 0))
    invalid = Counter()
    ratings_missing_by_category = Counter()
    customers = Counter()
    exact_rows = Counter()
    categories = {
        key: Counter() for key in HEADERS if key not in (*NUMERICAL, "Customer ID")
    }
    figures = {key: [] for key in NUMERICAL}
    row_count = invalid_count = malformed = flag_matches = comparable_flags = 0

    for cells in reader:
        row_count += 1
        if len(cells) != len(HEADERS):
            malformed += 1
            invalid_count += 1
            continue

        exact_rows[tuple(cells)] += 1
        row = dict(zip(header, map(str.strip, cells), strict=True))
        absent = {key for key, value in row.items() if not value}
        missing.update(absent)
        issues = absent - {"Review Rating"}
        customer_id = number(row["Customer ID"], integer=True)
        if customer_id is None or customer_id <= 0:
            issues.add("Customer ID")
        else:
            customers[customer_id] += 1

        for key, lower, upper, integer in (
            ("Age", 0, 120, True),
            ("Purchase Amount (USD)", 0, None, False),
            ("Review Rating", 1, 5, False),
            ("Previous Purchases", 0, None, True),
        ):
            if key in absent:
                continue
            value = number(row[key], integer=integer)
            if (
                value is None
                or value < lower
                or (upper is not None and value > upper)
                or (key == "Purchase Amount (USD)" and value == 0)
            ):
                issues.add(key)
            else:
                figures[key].append(value)

        for key, distribution in categories.items():
            if key not in absent:
                distribution[row[key]] += 1
        issues.update(key for key in FLAGS if row[key] not in {"Yes", "No"})
        invalid.update(issues)
        invalid_count += bool(issues)

        if "Review Rating" in absent:
            ratings_missing_by_category[row["Category"] or "(missing)"] += 1
        if not {"Discount Applied", "Promo Code Used"} & issues:
            comparable_flags += 1
            flag_matches += row["Discount Applied"] == row["Promo Code Used"]

    complete_width = row_count - malformed
    missing_cells = sum(missing.values())
    return {
        "dataset_id": "shopping_snapshot",
        "raw_sha256": hashlib.sha256(raw).hexdigest(),
        "rows": row_count,
        "columns": len(HEADERS),
        "well_formed_rows": complete_width,
        "malformed_rows": malformed,
        "invalid_rows": invalid_count,
        "invalid_or_missing_required_by_column": dict(invalid),
        "exact_duplicate_rows": sum(count - 1 for count in exact_rows.values()),
        "unique_valid_customer_ids": len(customers),
        "repeated_customer_id_rows": sum(count - 1 for count in customers.values()),
        "missing_cells": missing_cells,
        "missing_cell_percentage": (
            round(100 * missing_cells / (complete_width * len(HEADERS)), 4)
            if complete_width else None
        ),
        "missing_by_column": {
            key: {
                "count": count,
                "percentage": round(100 * count / complete_width, 4) if complete_width else None,
            }
            for key, count in missing.items()
        },
        "missing_ratings_by_category": dict(ratings_missing_by_category),
        "discount_promo_match": {"matched_rows": flag_matches, "compared_rows": comparable_flags},
        "numeric_statistics": {key: summarize(values) for key, values in figures.items()},
        "total_valid_purchase_amount_usd": round(math.fsum(figures["Purchase Amount (USD)"]), 2),
        "categorical_distributions": {key: dict(counts) for key, counts in categories.items()},
        "limitations": [
            "Source describes simulated shopping data.",
            "One observed purchase per dataset-local customer ID in the pinned input.",
            "No purchase timestamps, invoices, written review text or purchase channel.",
            "Distributions cover well-formed rows. Numeric summaries omit missing and invalid values.",
            "Categorical distributions retain observed labels, including any invalid flag values.",
            "Invalid row counts cover width, required values, numeric checks and Yes/No flags.",
            "Duplicate rows and repeated IDs are reported separately from invalid rows.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, help="JSON destination, default is stdout")
    args = parser.parse_args()
    try:
        if args.output and (
            args.source.resolve() == args.output.resolve()
            or (args.output.exists() and args.output.samefile(args.source))
        ):
            raise ValueError("The output must differ from the raw input")
        report = json.dumps(profile(args.source), indent=2, sort_keys=True) + "\n"
        if args.output:
            args.output.write_text(report, encoding="utf-8", newline="\n")
        else:
            print(report, end="")
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f"Audit failed: {error}\n")


if __name__ == "__main__":
    main()
