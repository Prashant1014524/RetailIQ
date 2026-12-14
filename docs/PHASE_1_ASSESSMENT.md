# Phase 1 assessment

## 1. Reference repository

The workspace started empty, without a Git checkout. The assessment used a separate read-only review of the supplied GitHub project at commit `c606faea65e2a825d1eb154335f3d5a9dcae209e`. Its MIT notice credits Arsh Tiwari. See the [pinned reference project](https://github.com/ArshTiwari2004/customer-trends-data-analysis-SQL-Python-PowerBI/tree/c606faea65e2a825d1eb154335f3d5a9dcae209e).

| Artifact | What to carry forward | What to address in RetailIQ |
| --- | --- | --- |
| `customer_shopping_behavior.csv` | Use the exact snapshot as Dataset A. Preserve its bytes and track its checksum. | Document provenance and keep it as a local input. |
| `Customer_shopping_behaviour_analysis.ipynb` | Reuse the cleaning sequence and category-median rating imputation as a documented option. The notebook also generates age quartiles and a frequency-days proxy. | Keep observed ratings separately from imputed values. Fix unmapped observed labels `Annually` and `Every 3 Months` in the new pipeline. Use stable age bands for cross-refresh comparison. Configure DB connections via environment variables. The original notebook contains inline connection settings and uses table replacement. |
| `customer_behaviour_queries.sql` | Port ten questions on demographics, discount use, product ratings, shipping, subscriptions, purchase history and category rankings. | Add statement terminators where missing, explicit tie handling and clear denominators. Distinguish history counts from longitudinal repeat rate and purchase counts from unit demand. |
| PDF, PPTX, workflow image and README | Keep these as attributed reference artifacts. The README describes a PostgreSQL-to-Power BI workflow. | The pinned tree contains no PBIX. The CSV contains no written reviews or purchase-channel field. Use shipping method only as shipping method. |

The original notebook and SQL were inspected as source. DB-dependent execution and Power BI validation are Phase 2 work.

The original frequency mapping would leave 1,156 rows (29.64%) unmapped because of the two label mismatches.

## 2. Dataset schema

Dataset A has one observed shopping record per distinct dataset-local customer ID. Its 18 source fields and proposed types are listed in the [data dictionary](DATA_DICTIONARY.md). The dataset has a season label and a purchase-frequency label. Neither establishes an event date or a customer history.

## 3. Dataset quality

| Check | Result on the pinned CSV |
| --- | ---: |
| Data rows / columns | 3,900 / 18 |
| Unique customer IDs | 3,900 |
| Excess exact duplicate rows / repeated customer-ID rows | 0 / 0 |
| Missing cells | 37 of 70,200 (0.0527%) |
| Missing review ratings | 37 of 3,900 (0.9487%) |
| Missing cells in other fields | 0 |
| Invalid rows under the audit rules | 0 |
| Discount and promo flags equal | 3,900 of 3,900 |
| Purchase amount range / mean / median | $20–$100 / $59.7644 / $60 |
| Raw recorded purchase value | $233,081 |
| Observed rating range / mean | 2.5–5.0 / 3.7501 |
| Previous purchases range | 1–50 |
| Univariate 1.5×IQR flags across age, spending, observed ratings and previous purchases | 0 in each field |

Missing ratings are concentrated in clothing (19), accessories (11), footwear (5) and outerwear (2) in absolute counts. Keep the observed-rating denominator of 3,863 visible in BI. Retain both raw flags for lineage and exclude one from a feature set on this snapshot to avoid double-weighting their shared signal. The zero IQR flags do not settle whether unusual combinations exist. The source describes the snapshot as simulated, and the observed values alone cannot establish real business performance or causal effects. See the [machine-readable audit](../reports/shopping_snapshot_quality.json).

## 4. Feature feasibility

| Module | Dataset | Phase 1 decision |
| --- | --- | --- |
| EDA, statistical tests, SQL and Power BI | A | Supported for snapshot comparisons. Show sample sizes and effect sizes, and keep season comparisons descriptive. |
| K-Means, hierarchical clustering, DBSCAN and anomaly detection | A | Supported as exploratory work. Compare stability and interpretability. Anomaly flags require review. |
| Spending regression and ANN | A | Model one observed purchase amount with candidate fields available at the declared prediction point. Exclude rating, outcome-dependent fields and IDs. Check whether any model beats a simple baseline. |
| Frequency–monetary snapshot | A | Previous purchase count and observed purchase value support a descriptive proxy. Historical purchase totals and recency are unavailable. |
| RFM, retention and churn including ANN | B | Require timestamped orders with repeated customer IDs and completed follow-up windows. Enable after ingestion validates these conditions. |
| Sentiment, topic modeling, Simple RNN and LSTM | C | Use written review text and rating-derived sentiment labels. Track evaluation split and rating-proxy limitations. |
| Complaint classification and sentiment trends | C | Dataset C lacks verified complaint labels and review dates. Use unsupervised topics for themes. |
| Forecasting, recommendations, basket analysis and CLV | B | Optional after core delivery. Require appropriate dates, invoice lines or purchase history, depending on the task. |

## 5. Additional data requirements

Select UCI Online Retail II for dated invoice lines and the Women’s E-Commerce Clothing Reviews dataset for written reviews. Both are Phase 1 source selections. Download and validation belong to the phases that first use each source. The sources, licenses and acquisition checks are in the [data dictionary](DATA_DICTIONARY.md).

## 6. Architecture

Use a reproducible batch pipeline for ingestion, analysis and training. Serve analytical views and previously trained artifacts through FastAPI. React and Power BI consume dataset-specific outputs. See the [architecture diagram](ARCHITECTURE.md).

## 7. Database

Give each source its own namespace. Create separate tables for the shopping snapshot, historical invoices and written reviews. Use dataset-scoped keys in supported relationships and dataset-aware experiment metadata. See the [proposed tables, constraints and views](ARCHITECTURE.md).

## 8. Technology choices

| Layer | Choice and rationale |
| --- | --- |
| Analysis | Python, Pandas, NumPy, SciPy and Jupyter for reproducible audit and statistical work. Matplotlib, Seaborn and Plotly for exploratory plots. |
| Database and BI | PostgreSQL for keys and analytics. SQLAlchemy and Alembic for explicit schema control. Power BI and DAX for reporting over views and documented measures. |
| Classical models | scikit-learn pipelines for shared preprocessing, splits and baselines. Compare XGBoost against simpler candidates. Use Joblib for trusted artifacts and permutation importance or SHAP when suitable. |
| Neural models | TensorFlow/Keras for tabular ANN and recurrent text models. Use identical holdouts for comparison with classical models. Verify the Python/package compatibility matrix when pinning dependencies. |
| Traditional NLP | Regex and NLTK where needed for text normalization. scikit-learn bag of words, TF-IDF and topic modeling. Add spaCy if a later evaluation justifies it. |
| Serving | FastAPI, Pydantic and Uvicorn for typed API contracts. React, TypeScript, Vite, Tailwind, shadcn/ui, Recharts, TanStack Query and React Router for dashboard features. |
| Verification | Docker Compose, GitHub Actions, Pytest, Ruff and ESLint. The standalone Phase 1 audit uses only Python’s standard library. |

## 9. Development phases

1. Audit the baseline and decide what the datasets can support.
2. Build reusable preprocessing, EDA, statistical tests, PostgreSQL migrations and SQL views. Provide DAX and build instructions for Power BI.
3. Train segmentation, RFM, churn, spending and anomaly models. Record splits, baselines and model outcomes.
4. Train churn and spending ANNs and compare them on the same holdouts.
5. Prepare review text, compare bag of words and TF-IDF classifiers, and model topics.
6. Train Simple RNN and LSTM sentiment models and compare them with the classical models.
7. Serve analytics and model artifacts in FastAPI and build the nine dashboard pages in React.
8. Finish Compose, CI, integration tests, production documentation and the interview guide.
9. Evaluate optional forecasting, recommendations, market baskets, CLV and monitoring.

Each major phase ends with verification and a review checkpoint.

## 10. File plan

| Phase | Planned files |
| --- | --- |
| 1 | `README.md`, `.gitignore`, `PROJECT_PROGRESS.md`, three assessment documents in `docs/`, one audit script, one test module, one JSON audit and the local raw CSV. |
| 2 | `pipelines/etl/`, `notebooks/01_data_cleaning.ipynb`, `notebooks/02_eda.ipynb`, `sql/`, `backend/alembic/`, `powerbi/`. |
| 3–6 | `machine_learning/`, `deep_learning/`, `nlp/`, `pipelines/training/`, experiment notebooks and model documentation. |
| 7 | `backend/app/`, `frontend/`, inference wiring and `docs/API_DOCUMENTATION.md`. |
| 8 | `docker-compose.yml`, Dockerfiles, `.env.example`, CI workflows, integration tests, `docs/INTERVIEW_GUIDE.md` and `docs/BUSINESS_INSIGHTS.md`. |
| 9 | Optional module files after core review. |
