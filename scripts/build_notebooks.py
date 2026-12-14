"""Write and optionally execute the portfolio notebooks against local dataset artifacts."""

import argparse
from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
SETUP = """from pathlib import Path
import json
import sys

root = next(path for path in [Path.cwd(), *Path.cwd().parents] if (path / "retailiq").is_dir())
sys.path.insert(0, str(root))

import matplotlib.pyplot as plt
import pandas as pd
from IPython.display import display
from retailiq.etl import SHOPPING, RETAIL, REVIEWS, load_dataset
from retailiq.paths import ARTIFACTS, PROCESSED

plt.style.use("seaborn-v0_8-whitegrid")

def result(name):
    return json.loads((ARTIFACTS / "results" / f"{name}.json").read_text(encoding="utf-8"))

def experiments(category, metrics):
    rows = []
    for path in sorted((ARTIFACTS / "registry").glob(f"{category}-*.json")):
        entry = json.loads(path.read_text(encoding="utf-8"))
        rows.append({"algorithm": entry["algorithm"], "split": entry["split"],
                     **{name: entry["metrics"].get(name) for name in metrics}})
    return pd.DataFrame(rows)

def experiment(id):
    return json.loads((ARTIFACTS / "registry" / f"{id}.json").read_text(encoding="utf-8"))
"""

NOTEBOOKS = {
    "01_data_cleaning": [
        ("md", "# Shopping snapshot data cleaning\n\nStart with source grain, raw lineage, and quality checks. Run the ingestion CLI to publish a release. This notebook calls the same preprocessing logic for inspection."),
        ("py", """from retailiq.etl import FREQUENCY_DAYS, shopping_frame
from retailiq.paths import RAW

frame, audit = shopping_frame(RAW / "customer_shopping_behavior.csv")
display(pd.DataFrame(audit["missing_by_column"]).T.query("count > 0"))
display(frame.dtypes.rename("processed type").to_frame())
display(pd.Series({"rows": len(frame), "unique customers": frame.customer_id.nunique(),
                   "frequency gaps": frame.purchase_frequency_days.isna().sum(),
                   "spend USD": frame.purchase_amount_usd.sum()}))
display(pd.Series(FREQUENCY_DAYS, name="approximate days").to_frame())
"""),
        ("md", "Use observed ratings for reporting and show their denominator. Keep assessment figures tied to the source checksum. The frequency mapping is a label encoding for analysis. It does not measure the interval since an order."),
    ],
    "02_eda": [
        ("md", "# Exploratory and statistical analysis\n\nDataset A is a simulated, one-row-per-customer snapshot. Each revenue calculation is the sum of the observed USD purchase values."),
        ("py", """import plotly.express as px
import seaborn as sns
from retailiq.analytics import breakdown, overview, statistical_tests

frame = load_dataset(SHOPPING)
display(pd.Series(overview(frame)).to_frame("value"))
fig, axes = plt.subplots(2, 3, figsize=(13, 7), constrained_layout=True)
for axis, column in zip(axes[0], ["age", "purchase_amount_usd", "review_rating"]):
    axis.hist(frame[column].dropna(), bins=18, color="#4F806A")
    axis.set_title(column.replace("_", " ").title())
for axis, column in zip(axes[1], ["gender", "category", "season"]):
    frame.groupby(column).purchase_amount_usd.sum().sort_values().plot.barh(ax=axis, color="#77A790")
    axis.set_xlabel("Recorded USD")
plt.show()
category = pd.DataFrame(breakdown(frame, "category"))
px.bar(category, x="name", y="revenue", hover_data=["customers", "average_spend"],
       labels={"name": "Category", "revenue": "Recorded USD"},
       color_discrete_sequence=["#4F806A"]).show(renderer="plotly_mimetype")
"""),
        ("md", "Group totals combine group size with spending per record. Compare group means and counts alongside total recorded revenue. Seasonal labels support comparisons across categories of observations. A dated revenue trend requires transaction dates."),
        ("py", """for field in ["shipping_type", "payment_method", "subscription_status", "discount_applied", "frequency_of_purchases"]:
    print(field)
    display(pd.DataFrame(breakdown(frame, field))[["name", "customers", "average_spend", "review_rating"]])
fig, axes = plt.subplots(1, 3, figsize=(14, 4), constrained_layout=True)
frame.boxplot(column="purchase_amount_usd", by="category", ax=axes[0], rot=25)
axes[0].set_ylabel("Recorded USD")
axes[1].scatter(frame.previous_purchases, frame.purchase_amount_usd, alpha=.15, s=12, color="#4F806A")
axes[1].set(xlabel="Previous purchases", ylabel="Recorded USD")
correlation = frame[["age", "previous_purchases", "purchase_amount_usd", "review_rating"]].corr()
sns.heatmap(correlation, ax=axes[2], vmin=-1, vmax=1, cmap="PiYG", annot=True, fmt=".2f")
axes[2].tick_params(axis="x", labelrotation=40)
fig.suptitle("")
plt.show()
display(pd.DataFrame(statistical_tests(frame)).T)
"""),
        ("md", "Pearson examines linear association and Spearman examines monotonic rank association. Welch compares mean spend with unequal variances. Mann–Whitney tests rank differences when distributional assumptions are doubtful. The ANOVA and Kruskal–Wallis pair compares spending across categories. Check independence, group distributions, outliers, and expected chi-square cell counts. Interpret effect sizes and account for multiple exploratory tests before proposing a confirmatory study."),
    ],
    "03_customer_segmentation": [
        ("md", "# Shopping customer segmentation and historical RFM\n\nUse standardized numeric features and one-hot categorical inputs for clustering. K-Means provides a reusable assignment rule. Compare compactness, separation, and stability with hierarchical clustering and DBSCAN."),
        ("py", """data = result("segments")
display(pd.DataFrame(data["profiles"]))
comparison = pd.DataFrame(data["comparison"])
display(comparison)
kmeans = comparison.loc[comparison.algorithm.str.startswith("kmeans")]
fig, axes = plt.subplots(1, 3, figsize=(14, 4), constrained_layout=True)
axes[0].plot(range(2, 2 + len(kmeans)), kmeans.inertia, marker="o")
axes[0].set(xlabel="Clusters", ylabel="Inertia")
axes[1].bar(comparison.algorithm, comparison.silhouette, color="#4F806A")
axes[1].tick_params(axis="x", rotation=75)
for name, group in pd.DataFrame(data["pca"]).groupby("segment"):
    axes[2].scatter(group.x, group.y, s=13, alpha=.55, label=f"Segment {name + 1}")
axes[2].set(xlabel="PC1", ylabel="PC2")
axes[2].legend()
plt.show()
profiles = pd.DataFrame(data["profiles"]).set_index("name")[["discount_share", "subscription_share", "revenue_share"]]
fig, axes = plt.subplots(1, 2, figsize=(12, 4), constrained_layout=True)
profiles.revenue_share.plot.barh(ax=axes[0], color="#4F806A", xlabel="Segment")
heatmap = axes[1].imshow(profiles, vmin=0, vmax=1, cmap="Greens", aspect="auto")
axes[1].set_xticks(range(len(profiles.columns)), profiles.columns, rotation=30, ha="right")
axes[1].set_yticks(range(len(profiles)), profiles.index)
fig.colorbar(heatmap, ax=axes[1])
plt.show()
"""),
        ("md", "Historical RFM uses Dataset B and GBP. Higher recency points indicate more recent activity. Compare data-driven K-Means assignments with transparent quantile rules. Names express behavior within the selected observation window."),
        ("py", """rfm = result("rfm")
print("Historical cohort cutoff", rfm["as_of"])
display(pd.DataFrame(rfm["profiles"]))
display(pd.DataFrame(rfm["cluster_cross_tab"]))
"""),
    ],
    "04_churn_prediction": [
        ("md", "# Temporal customer inactivity prediction\n\nOpen a 180-day observation window before each cutoff and label 90 days of inactivity afterward. Train on earlier cutoffs and evaluate on a later test cohort with complete follow-up."),
        ("py", """from retailiq.retention import splits

folds, split = splits(load_dataset(RETAIL))
display(pd.DataFrame([
    {"cutoff": row.cutoff.iloc[0], "customers": len(row), "inactive share": row.target.mean()}
    for row in folds
]))
data = result("churn")
display(experiments("churn", ["accuracy", "precision", "recall", "f1", "roc_auc", "pr_auc", "brier"]))
picked = experiment(data["selected"])
print("Selected on validation PR-AUC:", picked["algorithm"])
display(pd.Series(picked["details"]["feature_importance"]).sort_values(ascending=False).to_frame("PR-AUC drop"))
fig, axes = plt.subplots(1, 2, figsize=(10, 4), constrained_layout=True)
for key, axis in zip(("roc_curve", "precision_recall_curve"), axes):
    x, y = zip(*picked["metrics"][key])
    axis.plot(x, y, color="#4F806A")
    axis.set_title(key.replace("_", " ").title())
plt.show()
"""),
        ("md", "A customer can occur in multiple temporal cohorts because a deployed model will rescore customers over time. Label windows do not overlap across chronological cutoffs. Feature perturbation and permutation importance describe model behavior. Evaluate calibration before treating scores as probabilities for business commitments."),
        ("py", """import shap
from retailiq.evaluation import load_entry
from retailiq.retention import FEATURES

tree = load_entry(experiment("churn-gradient-boosting"))
held_out = folds[-1][FEATURES].sample(200, random_state=42)
inputs = tree[0].transform(held_out)
values = shap.TreeExplainer(tree[-1])(inputs).values
display(pd.Series(abs(values).mean(axis=0), index=FEATURES).sort_values(ascending=False)
        .rename("mean |SHAP| in model output units").to_frame())
"""),
    ],
    "05_spending_prediction": [
        ("md", "# Observed purchase amount regression\n\nPredict one observed USD purchase from profile, calendar season, and prior purchase count. Restrict predictors to variables that could be available before the purchase amount is set."),
        ("py", """table = experiments("spending", ["mae", "mse", "rmse", "r2"])
display(table)
table.set_index("algorithm").mae.plot.barh(color="#4F806A", xlabel="Held-out MAE (USD)")
plt.show()
picked = experiment(result("spending")["selected"])
print("Selected by validation MAE:", picked["algorithm"])
pairs = pd.DataFrame(picked["details"]["actual_predicted"], columns=["actual", "predicted"])
fig, axes = plt.subplots(1, 2, figsize=(10, 4), constrained_layout=True)
axes[0].scatter(pairs.actual, pairs.predicted, alpha=.35, color="#4F806A")
axes[0].plot([20, 100], [20, 100], color="#754843", linestyle="--")
axes[0].set(xlabel="Actual USD", ylabel="Predicted USD")
axes[1].hist(pairs.actual - pairs.predicted, bins=22, color="#77A790")
axes[1].set(xlabel="Residual USD", ylabel="Test observations")
plt.show()
"""),
        ("md", "MAE is the average error in dollars. RMSE emphasizes larger errors and R² compares squared error against a constant reference. Use validation for model selection. Small holdout differences and R² near zero mean the available predictors have limited practical signal."),
    ],
    "06_anomaly_detection": [
        ("md", "# Unsupervised anomaly detection\n\nCompare Isolation Forest, Local Outlier Factor, z-score and IQR. A score is relative to the method's own definition of unusual behavior."),
        ("py", """data = result("anomalies")
display(pd.DataFrame(data["comparison"]))
flags = pd.DataFrame(data["flags"])
display(flags.groupby("method").head(4))
frame = load_dataset(SHOPPING)
flagged = frame.customer_id.isin(flags.customer_id)
fig, axes = plt.subplots(1, 2, figsize=(10, 4), constrained_layout=True)
axes[0].scatter(frame.previous_purchases[~flagged], frame.purchase_amount_usd[~flagged], s=7, alpha=.15)
axes[0].scatter(frame.previous_purchases[flagged], frame.purchase_amount_usd[flagged], s=11, alpha=.55, color="#A65560")
axes[0].set(xlabel="Previous purchases", ylabel="Recorded USD")
distribution = pd.DataFrame(data["distribution"])
axes[1].plot(distribution.score, distribution["count"], color="#4F806A")
axes[1].set(xlabel="LOF score", ylabel="Count")
plt.show()
"""),
        ("md", "The forest isolates observations through random splits. LOF measures relative neighborhood density. IQR and z-score operate feature by feature. Compare human review outcomes before interpreting flags as misconduct or data-entry errors."),
    ],
    "07_ann_classification": [
        ("md", "# Dense neural network for inactivity\n\nStandardize numeric features with training statistics. The input represents nine history features. ReLU hidden layers learn nonlinear combinations and the sigmoid produces an inactivity score. Forward propagation computes the loss, and backpropagation computes gradients used by Adam. Batch size controls how many examples contribute per update. Each epoch sees the training set once. Dropout and early stopping help limit overfitting."),
        ("py", """entry = experiment("churn-ann")
display(experiments("churn", ["f1", "roc_auc", "pr_auc", "brier"]))
history = pd.DataFrame(entry["details"]["history"])
history[["loss", "val_loss"]].plot(title="Binary cross-entropy")
plt.show()
history[["binary_accuracy", "val_binary_accuracy"]].plot(title="Training and validation accuracy")
plt.show()
display(pd.DataFrame(entry["metrics"]["confusion_matrix"], index=["Active", "Inactive"], columns=["Predicted active", "Predicted inactive"]))
fig, axes = plt.subplots(1, 2, figsize=(10, 4), constrained_layout=True)
for key, axis in zip(("roc_curve", "precision_recall_curve"), axes):
    x, y = zip(*entry["metrics"][key])
    axis.plot(x, y)
    axis.set_title(key.replace("_", " ").title())
plt.show()
"""),
        ("md", "The ANN and classical models use identical cutoff splits. Compare PR-AUC, Brier score and the confusion matrix at the stated threshold. Scores can shift with the retailer or time period."),
    ],
    "08_ann_regression": [
        ("md", "# Dense neural network for purchase amount\n\nUse the same spending holdout as the classical models. The linear output predicts USD and Huber loss reduces the influence of extreme residuals on the gradient."),
        ("py", """entry = experiment("spending-ann")
display(experiments("spending", ["mae", "rmse", "r2"]))
pd.DataFrame(entry["details"]["history"])[["loss", "val_loss"]].plot(title="Huber training and validation loss")
plt.show()
pairs = pd.DataFrame(entry["details"]["actual_predicted"], columns=["actual", "predicted"])
pairs.plot.scatter(x="actual", y="predicted", alpha=.4, title="ANN held-out predictions")
plt.show()
"""),
        ("md", "Check whether the ANN beats the median baseline by a meaningful margin. A dense network can model complicated interaction patterns when the inputs contain signal."),
    ],
    "09_nlp_preprocessing": [
        ("md", "# Review text preparation\n\nDataset C contains review body text and star ratings. Normalize HTML, URLs and contractions, preserve meaningful negations, and remove cross-split copies by splitting unique normalized texts."),
        ("py", """from retailiq.reviews import normalize, review_splits
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer

example = "<p>I didn't expect this to fit.</p> It's not tight! https://example.com"
print(normalize(example))
raw = load_dataset(REVIEWS)
train, val, test, split = review_splits(raw)
display(pd.DataFrame([part.sentiment.value_counts() for part in (train, val, test)], index=["train", "validation", "test"]))
for strategy in (CountVectorizer, TfidfVectorizer):
    vector = strategy(ngram_range=(1, 2), min_df=3, max_features=22000)
    train_matrix = vector.fit_transform(train.text)
    print(strategy.__name__, "training shape", train_matrix.shape, "test shape", vector.transform(test.text).shape)
"""),
        ("md", "Counts reflect repetition. TF-IDF downweights terms that occur across documents. Stemming and lemmatization trade vocabulary size for nuance. The deployed sentiment pipeline preserves surface forms and includes bigrams such as “not comfortable.”"),
        ("py", """import nltk
from nltk.stem import PorterStemmer, WordNetLemmatizer
from sklearn.metrics import f1_score
from sklearn.naive_bayes import MultinomialNB
from retailiq.reviews import content_tokens

nltk.data.path.insert(0, str(root / "data" / "nltk"))
stemmer = PorterStemmer()
lemma = WordNetLemmatizer()
variants = {"surface forms": normalize, "content words": lambda text: " ".join(content_tokens(text)),
            "Porter stem": lambda text: " ".join(stemmer.stem(token) for token in normalize(text).split())}
try:
    lemma.lemmatize("dresses")
except LookupError:
    print("Install the NLTK WordNet corpus to run the lemmatization comparison.")
else:
    variants["WordNet lemma"] = lambda text: " ".join(lemma.lemmatize(token) for token in normalize(text).split())
rows = []
sample = train.sample(4000, random_state=42)
for name, clean in variants.items():
    vector = CountVectorizer(ngram_range=(1, 2), min_df=3)
    inputs = vector.fit_transform(sample.text.map(clean))
    model = MultinomialNB(alpha=.5).fit(inputs, sample.sentiment)
    predictions = model.predict(vector.transform(val.text.map(clean)))
    rows.append({"normalization": name, "vocabulary": inputs.shape[1],
                 "validation macro-F1": f1_score(val.sentiment, predictions, average="macro")})
display(pd.DataFrame(rows))
"""),
    ],
    "10_sentiment_analysis": [
        ("md", "# Classical sentiment and topic modeling\n\nStars provide proxy labels. Ratings 1–2 map to negative, 3 to neutral, and 4–5 to positive. The model receives the text body. Macro-F1 weights all three classes equally."),
        ("py", """display(experiments("sentiment", ["f1", "precision", "recall", "accuracy"]))
data = result("sentiment")
print("Selected classical model:", data["selected"])
entry = experiment(data["selected"])
display(pd.DataFrame(entry["metrics"]["classification_report"]).T)
topics = pd.DataFrame(data["topics"])
display(topics[["id", "terms", "reviews", "sentiment"]])
topics.plot.bar(x="id", y="reviews", legend=False, color="#4F806A", xlabel="Topic", ylabel="Reviews")
plt.show()
display(pd.DataFrame(data["lda_topics"])[["id", "terms", "reviews", "sentiment"]])
"""),
        ("md", "NMF represents a review as a nonnegative combination of word themes. LDA represents each document as a probability distribution over topics learned from integer token counts. Inspect terms and representative reviews before attaching operational labels. The two methods' training diagnostics use different scales."),
    ],
    "11_rnn_lstm_sentiment": [
        ("md", "# Recurrent sentiment classification\n\nTextVectorization creates token IDs and fixed-length sequences. Embeddings are trainable vectors for each ID. The RNN updates a hidden state as tokens arrive. An LSTM uses input, forget, and output gates to manage a cell state and reduce vanishing-gradient pressure. The softmax output gives one score per sentiment class."),
        ("py", """display(experiments("sentiment", ["f1", "precision", "recall", "accuracy"]))
fig, axes = plt.subplots(1, 2, figsize=(10, 4), constrained_layout=True)
for name, axis in zip(("rnn", "lstm"), axes):
    entry = experiment(f"sentiment-{name}")
    history = pd.DataFrame(entry["details"]["history"])
    history[["loss", "val_loss"]].plot(ax=axis, title=name.upper())
    display(pd.DataFrame(entry["metrics"]["confusion_matrix"], columns=entry["metrics"]["labels"], index=entry["metrics"]["labels"]))
    display(pd.DataFrame(entry["metrics"]["classification_report"]).T)
plt.show()
"""),
        ("md", "Every sentiment candidate uses the same deduplicated test reviews. Sparse categorical cross-entropy uses integer class indices. Compare neutral errors separately because class support and language ambiguity differ across labels."),
    ],
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--kernel", default="python3")
    parser.add_argument("--only", nargs="+", choices=NOTEBOOKS)
    args = parser.parse_args()
    directory = ROOT / "notebooks"
    directory.mkdir(exist_ok=True)
    for name, cells in NOTEBOOKS.items():
        if args.only and name not in args.only:
            continue
        notebook = nbformat.v4.new_notebook(metadata={
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": args.kernel},
        })
        notebook.cells = [
            nbformat.v4.new_markdown_cell(cells[0][1]),
            nbformat.v4.new_code_cell(SETUP.strip()),
            *[nbformat.v4.new_code_cell(value.strip()) if kind == "py" else nbformat.v4.new_markdown_cell(value)
              for kind, value in cells[1:]],
        ]
        if args.execute:
            NotebookClient(notebook, timeout=180, kernel_name=args.kernel, resources={
                "metadata": {"path": str(ROOT)},
            }).execute()
        nbformat.validate(notebook)
        nbformat.write(notebook, directory / f"{name}.ipynb")
        print(f"{'Executed' if args.execute else 'Wrote'} {name}.ipynb", flush=True)


if __name__ == "__main__":
    main()
