# RetailIQ architecture

```mermaid
flowchart LR
    Sources["Shopping snapshot · invoices · reviews"] --> ETL["Dataset-specific ingestion"]
    ETL --> Data["Parquet releases and quality reports"]
    Data --> Train["Offline training and held-out evaluation"]
    Train --> Registry["Versioned Joblib and Keras artifacts"]
    Data --> Sync["PostgreSQL synchronization"]
    Registry --> Sync
    Sync --> PG[("PostgreSQL")]
    PG --> BI["SQL analysis and Power BI"]
    Registry --> API["FastAPI"]
    Data --> API
    API --> UI["React dashboard"]
```

## Data and serving

The source-specific ingestion module validates raw inputs, computes checksums, and publishes quality manifests after writing parquet. The data management upload endpoint handles one shopping CSV at a time and publishes an updated release for the web application. Synchronize with PostgreSQL explicitly after ingestion and training.

Training happens offline. Model comparisons are keyed by dataset ID, release, target category and split fingerprint. Selected classical prediction pipelines are loaded during API startup. Other model artifacts are loaded and cached on first use. Sequence classifiers reference a UTF-8 vocabulary from which the fitted vectorizer is reconstructed. Tabular neural models reference a checksum-verified fitted preprocessor. Anomaly review outcomes use a local SQLite store keyed by artifact version.

SQLite review state and the API’s in-process dataset registry are intended for a single deployment instance with a persistent artifact directory. Shared write operations across API replicas would require moving the admin workflow and review state to shared transactional infrastructure.

## PostgreSQL design

| Schema | Tables | Grain and relationships |
| --- | --- | --- |
| `catalog` | `datasets`, `releases`, `etl_runs`, `model_registry`, `published_models` | Source, immutable checksum release, publication logs, and model versions. A partial unique index permits one active release per source. |
| `shopping` | `customers`, `observations`, `segment_memberships` | Each customer has one observed purchase per snapshot release. Segment memberships reference the observation's dataset, customer and trained model version. |
| `retail` | `customers`, `products`, `invoices`, `invoice_lines`, `churn_scores` | Invoice headers use the source invoice code. The line owns the source sheet and row, date, price and quantity. Customer IDs can be missing on lines. Scores join to known historical customers and a model version. |
| `reviews` | `products`, `customer_reviews` | Clothing IDs and reviews are scoped to the review dataset. Rating is constrained to 1–5. |
| `bi` | Shopping fact, overview, product performance, invoice totals, review overview, model evaluation, segment observations and churn scores | Reporting views read active releases. Monetary values retain USD or GBP. Customer IDs from different sources never participate in a cross-source relationship. |

Alembic applies the schema and views in order. The database publisher loads records with PostgreSQL COPY inside release transactions. Current-release pointers move only after successful publication. A release row lock serializes model-result publication. Constraints cover identifiers, price/rating ranges, and risk scores. Indexes cover current release, customer history, invoice/product links, and score review.

## Stack

Python, Pandas, NumPy, SciPy, and Jupyter implement the analytical workflow. scikit-learn and XGBoost provide classical estimators. TensorFlow/Keras implement dense and recurrent models. NLTK normalization alternatives and SHAP diagnostics appear in notebooks. The application uses FastAPI, Pydantic, Uvicorn, React, TypeScript, Vite, Tailwind CSS, Recharts, TanStack Query, and React Router. The React UI uses project-owned components. Docker Compose, Alembic, GitHub Actions, Pytest, Ruff, and ESLint cover setup and verification.
