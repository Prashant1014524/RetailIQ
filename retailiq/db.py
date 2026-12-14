import argparse
import json
import os
from contextlib import closing

import pandas as pd
import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from retailiq.etl import RETAIL, REVIEWS, SHOPPING, SOURCES, load_dataset
from retailiq.evaluation import load_entry
from retailiq.paths import ARTIFACTS, PROCESSED

KEYS = ["dataset_id", "checksum"]


def copy_rows(cursor, table, frame, columns):
    schema, table = table.split(".")
    query = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(schema, table), sql.SQL(", ").join(map(sql.Identifier, columns)),
    )
    with cursor.copy(query) as copy:
        for row in frame[columns].itertuples(index=False, name=None):
            copy.write_row(tuple(None if pd.isna(value) else value for value in row))


def shopping(cursor, frame):
    customer = ["customer_id", "age", "gender", "location"]
    copy_rows(cursor, "shopping.customers", frame, KEYS + customer)
    flags = ["subscription_status", "discount_applied", "promo_code_used"]
    frame[flags] = frame[flags].eq("Yes")
    columns = ["customer_id", *[name for name in frame if name not in KEYS + customer]]
    copy_rows(cursor, "shopping.observations", frame, KEYS + columns)


def retail(cursor, frame):
    for table, columns in [
        ("retail.customers", ["customer_id"]),
        ("retail.products", ["stock_code"]),
        ("retail.invoices", ["invoice_no", "cancellation"]),
    ]:
        copy_rows(cursor, table, frame[KEYS + columns].dropna().drop_duplicates(), KEYS + columns)
    copy_rows(cursor, "retail.invoice_lines", frame, KEYS + [
        "source_sheet", "source_row", "invoice_no", "stock_code", "customer_id", "invoice_date",
        "quantity", "unit_price", "country", "description", "eligible_purchase",
    ])


def reviews(cursor, frame):
    copy_rows(cursor, "reviews.products", frame[KEYS + ["clothing_id"]].drop_duplicates(), KEYS + ["clothing_id"])
    copy_rows(cursor, "reviews.customer_reviews", frame, KEYS + [
        "review_id", "clothing_id", "title", "review_text", "rating", "sentiment",
    ])


WRITERS = {SHOPPING: shopping, RETAIL: retail, REVIEWS: reviews}


def sync_dataset(connection, dataset):
    manifest = json.loads((PROCESSED / f"{dataset}.json").read_text(encoding="utf-8"))
    checksum = manifest["raw_sha256"]
    currency = {SHOPPING: "USD", RETAIL: "GBP"}.get(dataset)
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute("INSERT INTO catalog.datasets VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                       (dataset, SOURCES[dataset][1], currency))
        # The row lock serializes release publication within a dataset.
        cursor.execute("SELECT dataset_id FROM catalog.datasets WHERE dataset_id=%s FOR UPDATE", (dataset,))
        cursor.execute("SELECT 1 FROM catalog.releases WHERE dataset_id=%s AND checksum=%s", (dataset, checksum))
        if cursor.fetchone() is None:
            cursor.execute("INSERT INTO catalog.releases (dataset_id, checksum, metadata) VALUES (%s, %s, %s)",
                           (dataset, checksum, Jsonb(manifest)))
            frame = load_dataset(dataset).assign(dataset_id=dataset, checksum=checksum)
            WRITERS[dataset](cursor, frame)
            cursor.execute("INSERT INTO catalog.etl_runs (dataset_id, checksum, row_count) VALUES (%s, %s, %s)",
                           (dataset, checksum, len(frame)))
        cursor.execute("UPDATE catalog.releases SET current_release=false WHERE dataset_id=%s AND current_release",
                       (dataset,))
        cursor.execute("UPDATE catalog.releases SET current_release=true WHERE dataset_id=%s AND checksum=%s",
                       (dataset, checksum))


def sync_models(connection):
    with connection.transaction(), connection.cursor() as cursor:
        for path in (ARTIFACTS / "registry").glob("*.json"):
            entry = json.loads(path.read_text(encoding="utf-8"))
            cursor.execute(
                "INSERT INTO catalog.model_registry SELECT %s, %s, dataset_id, checksum, %s "
                "FROM catalog.releases WHERE dataset_id=%s AND checksum=%s ON CONFLICT DO NOTHING",
                (entry["id"], entry["version"], Jsonb(entry), entry["dataset_id"], entry["release"]),
            )


def sync_intelligence(connection):
    for purpose, fallback, table in [
        ("segments", "segments-kmeans", "shopping.segment_memberships"),
        ("churn", None, "retail.churn_scores"),
    ]:
        path = ARTIFACTS / "results" / f"{purpose}.json"
        if not path.is_file():
            continue
        result = json.loads(path.read_text(encoding="utf-8"))
        model_id = result.get("selected", fallback)
        entry = json.loads((ARTIFACTS / "registry" / f"{model_id}.json").read_text(encoding="utf-8"))
        key = (entry["dataset_id"], entry["release"], entry["id"], entry["version"])
        with connection.transaction(), connection.cursor() as cursor:
            cursor.execute(
                "SELECT 1 FROM catalog.releases WHERE dataset_id=%s AND checksum=%s AND current_release FOR UPDATE",
                key[:2],
            )
            if cursor.fetchone() is None:
                continue
            cursor.execute(
                "SELECT version FROM catalog.published_models WHERE dataset_id=%s AND checksum=%s AND purpose=%s",
                (*key[:2], purpose),
            )
            active = cursor.fetchone()
            if active and active[0] == key[-1]:
                continue
            if purpose == "segments":
                from retailiq.shopping_models import SEGMENT_FEATURES

                observations = load_dataset(SHOPPING)
                model = load_entry(entry)
                segments = model.predict(observations[SEGMENT_FEATURES])
                names = {item["segment"]: item["name"] for item in result["profiles"]}
                rows = observations[["customer_id"]].assign(segment=segments)
                rows["segment_name"] = rows.segment.map(names)
                fields = ["customer_id", "segment", "segment_name"]
            else:
                rows = pd.DataFrame(result["customers"]).assign(as_of=result["as_of"])
                fields = ["as_of", "customer_id", "probability", "risk", "monetary_gbp"]
            rows = rows.assign(dataset_id=key[0], checksum=key[1], model_id=key[2], version=key[3])
            copy_rows(cursor, table, rows, KEYS + ["model_id", "version", *fields])
            cursor.execute(
                "INSERT INTO catalog.published_models (dataset_id, checksum, model_id, version, purpose) "
                "VALUES (%s,%s,%s,%s,%s) ON CONFLICT (dataset_id, checksum, purpose) DO UPDATE "
                "SET model_id=excluded.model_id, version=excluded.version",
                (*key, purpose),
            )
            print(f"{purpose} intelligence synchronized", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Publish processed RetailIQ data to PostgreSQL")
    parser.add_argument("dataset", choices=[*SOURCES, "all"])
    args = parser.parse_args()
    url = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)
    with closing(psycopg.connect(url, autocommit=True)) as connection:
        for dataset in SOURCES if args.dataset == "all" else [args.dataset]:
            sync_dataset(connection, dataset)
            print(f"{dataset} synchronized", flush=True)
        sync_models(connection)
        sync_intelligence(connection)


if __name__ == "__main__":
    main()
