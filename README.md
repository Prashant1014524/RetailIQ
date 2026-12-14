# RetailIQ

RetailIQ is an original end-to-end customer intelligence portfolio project. It turns a retail snapshot, historical invoice lines, and written reviews into dataset-specific analytics, predictive models, and a nine-page dashboard. PostgreSQL views support SQL analysis and Power BI. FastAPI serves predictions from saved artifacts, and the notebooks show how to explain the results in an interview.

![RetailIQ executive dashboard](reports/dashboard.png)

## Open the project

- **Notebooks** — [Data cleaning](notebooks/01_data_cleaning.ipynb), [EDA](notebooks/02_eda.ipynb), [segmentation and RFM](notebooks/03_customer_segmentation.ipynb), [churn](notebooks/04_churn_prediction.ipynb), [spending](notebooks/05_spending_prediction.ipynb), [anomalies](notebooks/06_anomaly_detection.ipynb), [ANN churn](notebooks/07_ann_classification.ipynb), [ANN spending](notebooks/08_ann_regression.ipynb), [NLP preprocessing](notebooks/09_nlp_preprocessing.ipynb), [sentiment and topics](notebooks/10_sentiment_analysis.ipynb), [RNN and LSTM](notebooks/11_rnn_lstm_sentiment.ipynb).
- **System** — [Architecture](docs/ARCHITECTURE.md), [data dictionary](docs/DATA_DICTIONARY.md), [API guide](docs/API_DOCUMENTATION.md), [PostgreSQL queries](sql/queries/business.sql), [Power BI setup](powerbi/README.md).
- **Results** — [Classical model notes](docs/ML_MODELS.md), [deep learning notes](docs/DL_MODELS.md), [NLP pipeline](docs/NLP_PIPELINE.md), [full measured metrics](reports/model_evaluation.json), [business insights](docs/BUSINESS_INSIGHTS.md), [interview guide](docs/INTERVIEW_GUIDE.md).

## Run the dashboard with Docker

This workspace already contains the downloaded data and trained artifacts. Run these commands from the project root.

```powershell
python scripts/configure_local.py
docker compose up -d --build
docker compose exec api alembic upgrade head
docker compose exec api python -m retailiq.db all
```

Open [RetailIQ](http://localhost:8080) or [Swagger UI](http://localhost:8080/docs). PostgreSQL is available on `localhost:55432`. The local settings script creates random credentials in the ignored `.env` file. Source data, processed releases, and trained models are persisted on the host. PostgreSQL uses a Compose volume. Use `docker compose down` to stop the stack while retaining the DB volume.

## Reproduce from source

Install Python 3.13, Node.js 22.12 or newer, and Docker Desktop if using PostgreSQL through Compose. The following PowerShell commands create the data and models for a fresh checkout.

```powershell
py -3.13 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-dev.txt -r requirements-dl.txt
& $py scripts/fetch_datasets.py all
& $py -m retailiq.etl all
& $py -m retailiq.train core
& $py -m retailiq.train neural --epochs 10
& $py -m retailiq.evaluate
```

Re-run one model family with `& $py -m retailiq.train churn` or `& $py -m retailiq.train sentiment`. Restart the API after publishing new training artifacts. Re-run `retailiq.db all` to refresh PostgreSQL. Compose starts the app without training jobs. A clean checkout with no data or artifacts shows capability and empty-state messages until ingestion and training run.

To execute all notebooks, use the project environment and run the following. The NLTK corpus enables the WordNet variant in Notebook 09.

```powershell
& $py -c "import nltk; nltk.download('wordnet', download_dir='data/nltk')"
& $py scripts/build_notebooks.py --execute
```

For local development, run `& $py -m uvicorn backend.app.main:app --reload` from the project root. In another shell run `npm ci` and `npm run dev` from `frontend/`. The Vite proxy forwards API calls from [localhost:5173](http://localhost:5173) to port 8000. The development API uses processed data and artifacts directly. PostgreSQL supplies the SQL and Power BI surfaces.

## What was measured

| Experiment | Held-out result |
| --- | --- |
| Spending | The selected median baseline had MAE **$20.98**. Linear regression scored $20.80 on the test split, and the ANN scored $21.00. The small differences and near-zero R² show weak signal. |
| Inactivity | The validation-selected Gradient Boosting classifier had average precision **0.743** and ROC AUC **0.740**. The ANN achieved 0.753 and 0.743 on the same later cohort. |
| Sentiment | Bag-of-words Naive Bayes achieved macro-F1 **0.660**, TF-IDF logistic regression **0.630**, LSTM **0.559**, and Simple RNN **0.512** on the same test reviews. |
| Shopping segmentation | Selected K-Means found **2 clusters**, silhouette **0.266** and stability ARI **1.000** on the recorded subsample check. |

The results apply to the listed releases, targets, and splits. Snapshot spending is descriptive and low-signal. Historical inactivity covers 90 days. Sentiment uses star-rating proxies. Review dates and verified complaint labels are unavailable. The Power BI deliverables are PostgreSQL views, DAX, and report-building instructions.

## Attribution

Shopping Snapshot uses the unchanged CSV from the pinned reference project by Arsh Tiwari. The exploratory work, pipelines, app, SQL schema, and models in RetailIQ were implemented for this project. The source CSV stays local while its original data license remains unverified. [Reference repository](https://github.com/ArshTiwari2004/customer-trends-data-analysis-SQL-Python-PowerBI/tree/c606faea65e2a825d1eb154335f3d5a9dcae209e)

Online Retail II is by Daqing Chen, licensed CC BY 4.0. Women’s E-Commerce Clothing Reviews was shared by nicapotato under CC0. Refer to the data dictionary for each source version and checksum. [UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii) · [Kaggle apparel reviews](https://www.kaggle.com/nicapotato/womens-ecommerce-clothing-reviews)
