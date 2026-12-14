import html
import re

import pandas as pd
from sklearn.decomposition import NMF, LatentDirichletAllocation
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, CountVectorizer, TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import make_pipeline
from sklearn.svm import LinearSVC

from retailiq.analytics import records
from retailiq.etl import REVIEWS
from retailiq.evaluation import SEED, class_metrics, fingerprint, save_candidate, timed
from retailiq.paths import ARTIFACTS, write_json

LABELS = ["negative", "neutral", "positive"]
CONTENT_STOP_WORDS = sorted(ENGLISH_STOP_WORDS - {"not", "no", "never", "nor", "neither"})


def normalize(text: str) -> str:
    text = html.unescape(text).casefold().replace("’", "'")
    text = re.sub(r"https?://\S+|www\.\S+|<[^>]*>", " ", text)
    text = re.sub(r"\bwon't\b", "will not", text)
    text = re.sub(r"\bcan't\b", "can not", text)
    text = re.sub(r"n't\b", " not", text)
    return " ".join(re.findall(r"[\w]+|[!?]+", text))


def content_tokens(text: str) -> list[str]:
    """Tokenize the normalized text while retaining polarity-bearing negation."""
    return [token for token in normalize(text).split() if token not in CONTENT_STOP_WORDS]


def review_splits(frame):
    corpus = frame.dropna(subset=["review_text"]).sort_values("review_id").copy()
    corpus["text"] = corpus.review_text.map(normalize)
    corpus = corpus.loc[corpus.text.str.contains(r"\w", regex=True)]
    # Conflicting labels for equivalent text cannot supply a consistent target.
    consistent = corpus.groupby("text").sentiment.transform("nunique").eq(1)
    corpus = corpus.loc[consistent].drop_duplicates("text")
    train, holdout = train_test_split(corpus, test_size=0.30, random_state=SEED, stratify=corpus.sentiment)
    val, test = train_test_split(holdout, test_size=0.50, random_state=SEED, stratify=holdout.sentiment)
    return train, val, test, fingerprint(LABELS, *[part.review_id.tolist() for part in (train, val, test)])


def train_reviews(frame):
    train, val, test, split = review_splits(frame)
    entries = []
    baseline = DummyClassifier(strategy="most_frequent")
    _, elapsed = timed(baseline.fit, train[["review_id"]], train.sentiment)
    predicted, latency = timed(baseline.predict, test[["review_id"]])
    save_candidate("sentiment", "majority", REVIEWS, split, baseline,
                   class_metrics(test.sentiment, predicted, LABELS), elapsed, latency, {
        "parameters": baseline.get_params(), "train_rows": len(train), "validation_rows": len(val),
        "test_rows": len(test), "inference_supported": False,
    })
    for vec_name, vectorizer in [("bow", CountVectorizer), ("tfidf", TfidfVectorizer)]:
        for name, estimator in [
            ("naive-bayes", MultinomialNB(alpha=0.5)),
            ("logistic", LogisticRegression(class_weight="balanced", max_iter=1000, random_state=SEED)),
            ("linear-svm", LinearSVC(class_weight="balanced", random_state=SEED)),
        ]:
            vector = vectorizer(preprocessor=normalize, ngram_range=(1, 2), min_df=3, max_features=22000)
            model = make_pipeline(vector, estimator)
            _, duration = timed(model.fit, train.text, train.sentiment)
            predicted, latency = timed(model.predict, test.text)
            validation = class_metrics(val.sentiment, model.predict(val.text), LABELS)
            entry = save_candidate("sentiment", f"{vec_name}-{name}", REVIEWS, split, model,
                                   class_metrics(test.sentiment, predicted, LABELS), duration, latency, {
                "validation_macro_f1": validation["f1"], "train_rows": len(train),
                "validation_rows": len(val), "test_rows": len(test),
                "parameters": {"ngram_range": [1, 2], "min_df": 3, "max_features": 22000, **estimator.get_params()},
            })
            entries.append(entry)
    best = max(entries, key=lambda entry: entry["details"]["validation_macro_f1"])
    corpus = pd.concat([train, val, test], ignore_index=True)
    topic_split = fingerprint(corpus.review_id.tolist())
    profiles_by_method = {}
    for method, vector_class, topic_model in [
        ("nmf", TfidfVectorizer, NMF(7, init="nndsvda", max_iter=350, random_state=SEED)),
        ("lda", CountVectorizer, LatentDirichletAllocation(
            n_components=7, max_iter=12, learning_method="online", random_state=SEED, n_jobs=2,
        )),
    ]:
        vectorizer = vector_class(stop_words=CONTENT_STOP_WORDS, min_df=10, max_df=0.85, max_features=8000)
        matrix = vectorizer.fit_transform(corpus.text)
        weights, elapsed = timed(topic_model.fit_transform, matrix)
        corpus["topic"] = weights.argmax(axis=1)
        terms = vectorizer.get_feature_names_out()
        profiles = []
        for topic in range(weights.shape[1]):
            member = corpus.loc[corpus.topic.eq(topic)]
            nearest = member.iloc[weights[member.index, topic].argsort()[::-1][:3]]
            profiles.append({
                "id": topic + 1, "terms": terms[topic_model.components_[topic].argsort()[:-9:-1]].tolist(),
                "reviews": len(member), "sentiment": member.sentiment.value_counts().to_dict(),
                "examples": records(nearest[["review_id", "review_text", "sentiment"]]),
            })
        profiles_by_method[method] = profiles
        diagnostics = ({"reconstruction_error": float(topic_model.reconstruction_err_)} if method == "nmf"
                       else {"training_perplexity": float(topic_model.bound_)})
        save_candidate("topics", method, REVIEWS, topic_split, make_pipeline(vectorizer, topic_model),
                       diagnostics, elapsed, 0, {"parameters": topic_model.get_params()})
    write_json(ARTIFACTS / "results" / "sentiment.json", {
        "selected": best["id"], "distribution": frame.sentiment.value_counts().to_dict(),
        "topics": profiles_by_method["nmf"], "lda_topics": profiles_by_method["lda"], "training_texts": len(corpus),
    })
