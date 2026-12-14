# RetailIQ project progress

## Core build · 12–13 December 2026

Continued from the reference audit to the full standalone project after the user requested a single build. The local Compose stack exposes the dashboard at `http://localhost:8080` and PostgreSQL at `localhost:55432`.

| Phase | Delivered |
| --- | --- |
| Data analytics | Reusable ingestion for three source releases, quality manifests, two initial notebooks, two Alembic migrations, PostgreSQL reporting views, ten business queries and Power BI DAX. |
| Classical ML | Shopping clusters, historical RFM, forward-validated inactivity, purchase-amount regressors, four anomaly methods and model metadata. |
| Deep learning | Dense classification and regression, train/test comparisons, `.keras` artifacts and fitted preprocessing companions. |
| NLP | Rating-proxy sentiment, comparisons of text preprocessing and representations, supervised classical classifiers, and NMF and LDA topics. |
| Recurrent NLP | Simple RNN and LSTM with shared held-out reviews, classification reports and training curves. |
| Serving | FastAPI, nine React pages, prediction forms, upload and anomaly review controls, deterministic recommendations and a measured model laboratory. |
| Deployment and portfolio | Docker Compose, GitHub Actions workflow, tests, complete notebook set, screenshots, technical guides and interview preparation. |

### Files and measurements

- Source code lives in `retailiq/`, `backend/`, `frontend/`, and `scripts/`. Database migrations are in `backend/alembic/` and analytical SQL is in `sql/`.
- The [notebook index](README.md#open-the-project) links all 11 executed notebooks. Directions, DAX and PostgreSQL connection steps are in the [Power BI guide](powerbi/README.md).
- Published 35 measured experiment records in the [evaluation export](reports/model_evaluation.json). The selected spending model had $20.98 held-out MAE. Selected classical inactivity average precision was 0.743, and the ANN scored 0.753. The selected sentiment pipeline had 0.660 macro-F1.
- PostgreSQL publication contains 3,900 segment observations, 3,477 historical inactivity scores, 1,033,036 invoice lines, and 23,486 review records.

### Local verification

- Ran `scripts/fetch_datasets.py all` and verified all three source checksums. Ran each `retailiq.etl` and `retailiq.train` module on the real datasets, then exported metrics with `retailiq.evaluate`.
- Executed all notebooks with `scripts/build_notebooks.py --execute`. Documented source granularity, split timing, leakage prevention, and baseline interpretation.
- Ran Ruff, Pytest with PostgreSQL, npm lint, TypeScript checks and the production frontend build. All 16 tests passed, including the portable Unicode vocabulary regression test.
- Built and ran Docker Compose locally. The packaged stack passed 22 API reads and six prediction requests, including both recurrent models. Verified all nine packaged dashboard routes, the LSTM form, and the dashboard screenshot. Native browser checks also covered customer search, mobile navigation and theme switching.

Power BI is delivered as SQL views, DAX and layout instructions. A PBIX was not produced. The GitHub Actions workflow is configured for a remote CI run. Optional forecasting, recommendations, basket mining, lifetime value and the autoencoder remain future work. Review complaint classification and sentiment trend charts require additional labeled or dated data.

## Phase 1 · Repository and dataset assessment

Completed on 12 December 2026. The following records the reference assessment before the standalone build.

### Delivered

- [Repository assessment](docs/PHASE_1_ASSESSMENT.md) with the upstream inventory, notebook and SQL review, feasibility matrix, technology rationale and file plan.
- [Data dictionary](docs/DATA_DICTIONARY.md) with all 18 snapshot fields, provenance, selected transaction and text sources, and initial churn window design.
- [Architecture and database proposal](docs/ARCHITECTURE.md) covering ingestion, normalization, analytics, training and serving.
- [Audit script](scripts/profile_shopping_snapshot.py), [tests](tests/test_profile_shopping_snapshot.py), and [measured quality report](reports/shopping_snapshot_quality.json).
- [README](README.md) with reproducibility instructions and attribution. `.gitignore` and an unchanged local copy of `data/raw/customer_shopping_behavior.csv` were added.

### Commands and verification

| Command | Result |
| --- | --- |
| `git status --short` | Workspace initially had no Git checkout or existing project files. |
| `git ls-remote <upstream> HEAD`, `git clone --depth 1 <upstream> <temp-checkout>`, `git ls-tree --long --full-tree -r HEAD` | Inspected reference commit `c606faea65e2a825d1eb154335f3d5a9dcae209e` and confirmed the tracked artifact inventory. |
| `Copy-Item`, `Get-FileHash -Algorithm SHA256` and `curl.exe --fail --location` | Local copy and independent pinned download matched the audited SHA-256. |
| `python scripts/profile_shopping_snapshot.py data/raw/customer_shopping_behavior.csv --output reports/shopping_snapshot_quality.json` | Generated the versionable report with Python 3.14. The same CLI on Python 3.13 reproduced the report and agreed with the independent CSV profile. |
| `python -m unittest discover -s tests -v` and `py -3.13 -m unittest discover -s tests -v` | Five tests passed on each interpreter. |

### Measured results

The snapshot has 3,900 rows and 18 columns. The audit found 37 missing ratings, zero excess duplicate records, zero repeated customer-ID rows and zero invalid records under the documented rules. Observed spend totals $233,081. No model evaluation applies to this phase.

### Concepts and limitations

- Data grain determines metric validity. One observation per customer supports cross-sectional comparisons. RFM and churn require dated repeat activity and a follow-up horizon.
- Mean rating uses observed ratings. Any model feature imputation must be documented and fit within training folds where applicable.
- A repository license and upstream data provenance are separate. The raw snapshot is local while its originating rights statement remains unverified. Dated transactions and written reviews are selected sources and still require ingestion and validation.
- The legacy notebook and SQL were inspected. PostgreSQL execution and Power BI validation remain pending. The pinned repository contains no PBIX.

### Remaining

Phase 2 includes reusable validation and cleaning, processed data generation, exploratory and statistical notebooks, PostgreSQL migrations and ingestion, business SQL, and Power BI views, DAX and connection guidance. Phases 3–9 are tracked in the [implementation plan](docs/PHASE_1_ASSESSMENT.md).
