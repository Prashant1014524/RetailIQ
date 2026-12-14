# RetailIQ interview guide

## 60-second introduction

I built RetailIQ to show how a retail analyst can turn different source types into measurable decisions. Shopping snapshots support customer and product reporting. UK retailer invoice lines support temporal inactivity and RFM. Apparel reviews support sentiment and themes. I built reusable ingestion, SQL views, shared training pipelines, and a React dashboard served by FastAPI. I used baselines and held-out measures to decide which results were worth surfacing.

## Questions to practice

| Interview topic | Question | Points to cover |
| --- | --- | --- |
| Architecture | What happens between a new file and the dashboard? | Raw checksum and validation, processed release, database transaction if synchronized, offline learning, manifest, FastAPI startup, React query. |
| Data design | Why are the datasets scoped separately? | The same integer can identify unrelated people or products. Datasets carry different grains, targets and currencies. |
| SQL | How would you rank products within category with deterministic results? | Aggregate within category first, apply `ROW_NUMBER` partitioned by category, and use a stable tie-break. Use `RANK` when tied products should share rank. |
| SQL | How is repeat purchase measured? | Count distinct eligible invoices per identified historical customer, then divide repeat buyers by identified buyers. A snapshot prior purchase count serves a different purpose. |
| Classical ML | How did you prevent churn leakage? | Observation ends before cutoff, future windows generate labels, folds advance forward, test follows validation, and preprocessing fits on training rows. |
| Model selection | Why did you serve a median baseline? | Selection used validation MAE. The supervised alternatives showed little test-R² signal and small dollar differences. |
| Unsupervised ML | Can a good silhouette score prove business value? | It measures cohesion and separation under the chosen representation. Review stability and features driving separation. |
| Deep learning | Why use Huber loss or sigmoid? | Huber limits large residual gradients for regression. Sigmoid maps one binary output to a probability-like score. |
| Recurrent NLP | How does an LSTM differ from a simple RNN? | Gates regulate a cell state across sequence positions. Both use the same review split and learned embeddings. |
| NLP | Why retain negation and use macro-F1? | A negated adjective changes meaning. Macro-F1 weights all three classes evenly despite unequal class counts. |
| Deployment | How do you avoid training on API requests? | Train on a CLI, save versioned artifacts, verify checksums, cache loaded models, gate by active release. |
| Docker | What persists across restarts? | PostgreSQL volume, host-mounted data and artifacts, and review state. Publish only the local dashboard and database ports. |
| API | How do you handle incompatible requests? | Typed bounds and categories, release-specific discovery, invalid requests return 422, unavailable models return 503. |

## Project trade-offs worth discussing

The shopping source is simulated, so conclusions are exploratory. Historical customer measures depend on eligibility rules for returns and missing identifiers. Review labels proxy sentiment with ratings. A stronger follow-up would validate score calibration on a newer customer cohort and collect explicit outcomes for anomaly review and promotion experiments.
