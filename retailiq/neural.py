import hashlib
from uuid import uuid4

import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

from retailiq.etl import RETAIL, REVIEWS, SHOPPING
from retailiq.evaluation import SEED, class_metrics, regression_metrics, save_candidate, timed
from retailiq.paths import ARTIFACTS, write_json
from retailiq.retention import FEATURES, splits
from retailiq.reviews import LABELS, review_splits
from retailiq.shopping_models import SPEND_CAT, SPEND_FEATURES, SPEND_NUM, preprocessor, spend_split


def framework():
    import tensorflow as tf

    tf.keras.utils.set_random_seed(SEED)
    return tf


def fit_network(tf, model, train, val, test, epochs, batch, learning_rate, loss, metrics, weights=None):
    model.compile(optimizer=tf.keras.optimizers.Adam(learning_rate), loss=loss, metrics=metrics)
    checkpoints = ARTIFACTS / "checkpoints"
    checkpoints.mkdir(parents=True, exist_ok=True)
    path = checkpoints / f"{uuid4().hex}.weights.h5"
    history, elapsed = timed(
        model.fit, train[0], train[1], validation_data=val, epochs=epochs, batch_size=batch,
        verbose=0, class_weight=weights,
        callbacks=[
            tf.keras.callbacks.EarlyStopping(monitor="val_loss", patience=4),
            tf.keras.callbacks.ModelCheckpoint(path, monitor="val_loss", save_best_only=True, save_weights_only=True),
        ],
    )
    try:
        model.load_weights(path)
    finally:
        path.unlink(missing_ok=True)
    prediction, latency = timed(model.predict, test, batch_size=batch, verbose=0)
    return history.history, prediction, elapsed, latency


def companion(prep):
    directory = ARTIFACTS / "preprocessors"
    directory.mkdir(parents=True, exist_ok=True)
    artifact = directory / f"{uuid4().hex}.joblib"
    joblib.dump(prep, artifact, compress=3)
    return {"artifact": artifact.relative_to(ARTIFACTS).as_posix(),
            "artifact_sha256": hashlib.sha256(artifact.read_bytes()).hexdigest()}


def text_vectorizer(tf, vocabulary=None):
    return tf.keras.layers.TextVectorization(
        max_tokens=9000, output_sequence_length=60, standardize=None, vocabulary=vocabulary,
    )


def save_vocabulary(vector):
    # TextVectorization's packaged vocabulary can inherit the training host's
    # text encoding. An explicit UTF-8 manifest travels between platforms.
    path = ARTIFACTS / "preprocessors" / f"{uuid4().hex}.json"
    write_json(path, {"vocabulary": vector.get_vocabulary()})
    return {"artifact": path.relative_to(ARTIFACTS).as_posix(),
            "artifact_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def dense_network(tf, inputs, activation, output_bias=0.0):
    return tf.keras.Sequential([
        tf.keras.Input(shape=(inputs,)),
        tf.keras.layers.Dense(64, activation="relu", kernel_regularizer=tf.keras.regularizers.l2(0.001)),
        tf.keras.layers.Dropout(0.2),
        tf.keras.layers.Dense(32, activation="relu"),
        tf.keras.layers.Dense(16, activation="relu"),
        tf.keras.layers.Dense(1, activation=activation, bias_initializer=tf.keras.initializers.Constant(output_bias)),
    ])


def train_tabular(frame, category, epochs, batch, learning_rate):
    tf = framework()
    binary = category == "churn"
    if binary:
        folds, split = splits(frame)
        train, val, test = pd.concat(folds[:2], ignore_index=True), folds[2], folds[3]
        dataset, features, target, prep = RETAIL, FEATURES, "target", StandardScaler()
    else:
        train, val, test, split = spend_split(frame)
        dataset, features, target = SHOPPING, SPEND_FEATURES, "purchase_amount_usd"
        prep = preprocessor(SPEND_NUM, SPEND_CAT)
    x_train = prep.fit_transform(train[features]).astype(np.float32)
    x_val = prep.transform(val[features]).astype(np.float32)
    x_test = prep.transform(test[features]).astype(np.float32)
    y_train, y_val, y_test = (part[target].to_numpy(dtype=np.float32) for part in (train, val, test))
    weights = {int(label): len(train) / (2 * int(count)) for label, count in train[target].value_counts().items()} if binary else None
    model = dense_network(tf, x_train.shape[1], "sigmoid" if binary else "linear",
                          output_bias=0 if binary else float(y_train.mean()))
    history, prediction, elapsed, latency = fit_network(
        tf, model, (x_train, y_train), (x_val, y_val), x_test, epochs, batch, learning_rate,
        "binary_crossentropy" if binary else tf.keras.losses.Huber(),
        ["binary_accuracy"] if binary else ["mae"], weights,
    )
    p = prediction[:, 0]
    metrics = class_metrics(y_test, p >= 0.5, [0, 1], p) if binary else regression_metrics(y_test, p)
    details = {
        "preprocessor": companion(prep), "history": history, "features": features,
        "train_rows": len(train), "validation_rows": len(val), "test_rows": len(test),
        "parameters": {"epochs_limit": epochs, "batch_size": batch, "learning_rate": learning_rate},
    }
    if not binary:
        details["actual_predicted"] = np.column_stack([y_test, p]).tolist()
    save_candidate(category, "ann", dataset, split, model, metrics, elapsed, latency, details, keras=True)


def train_sequence(frame, epochs, batch, learning_rate):
    tf = framework()
    train, val, test, split = review_splits(frame)
    raw_train, raw_val, raw_test = (
        tf.constant(part.text.tolist(), dtype=tf.string) for part in (train, val, test)
    )
    y_train, y_val = (
        part.sentiment.map(LABELS.index).to_numpy(dtype=np.int32) for part in (train, val)
    )
    weights = {int(label): len(train) / (len(LABELS) * count)
               for label, count in zip(*np.unique(y_train, return_counts=True), strict=True)}
    vector = text_vectorizer(tf)
    vector.adapt(raw_train)
    x_train, x_val, x_test = (vector(text) for text in (raw_train, raw_val, raw_test))
    vocabulary = save_vocabulary(vector)
    for name, recurrent in [("rnn", tf.keras.layers.SimpleRNN), ("lstm", tf.keras.layers.LSTM)]:
        model = tf.keras.Sequential([
            tf.keras.Input(shape=(60,), dtype=tf.int64),
            tf.keras.layers.Embedding(vector.vocabulary_size(), 32, mask_zero=True), recurrent(32),
            tf.keras.layers.Dropout(0.25), tf.keras.layers.Dense(24, activation="relu"),
            tf.keras.layers.Dense(len(LABELS), activation="softmax"),
        ])
        history, probabilities, elapsed, latency = fit_network(
            tf, model, (x_train, y_train), (x_val, y_val), x_test, epochs, batch, learning_rate,
            "sparse_categorical_crossentropy", ["accuracy"], weights,
        )
        prediction = np.array(LABELS)[probabilities.argmax(axis=1)]
        save_candidate("sentiment", name, REVIEWS, split, model,
                       class_metrics(test.sentiment, prediction, LABELS), elapsed, latency, {
            "history": history, "train_rows": len(train), "validation_rows": len(val), "test_rows": len(test),
            "preprocessor": vocabulary,
            "parameters": {"epochs_limit": epochs, "batch_size": batch,
                           "learning_rate": learning_rate, "sequence_length": 60, "embedding_size": 32},
        }, keras=True)
