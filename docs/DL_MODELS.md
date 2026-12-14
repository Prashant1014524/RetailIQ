# Deep learning models

## ANN for inactivity and spending

The TensorFlow models consume the same train, validation, and test partitions as the classical candidates. Churn uses a fitted numeric scaler, training-class weights and a sigmoid output with binary cross-entropy loss. Spending uses median imputation, a scaled numeric branch, one-hot categories and a linear output with Huber loss.

Three Dense layers of 64, 32 and 16 neurons learn transformations of the input. ReLU introduces nonlinearity. A dropout layer stochastically disables activations during training, and L2 regularization penalizes large first-layer weights. Forward propagation generates predictions. Backpropagation applies the chain rule to compute gradients, and Adam adapts the gradient step using momentum and squared gradient estimates. Each batch contributes one optimizer update, and each epoch iterates over the training partition. Early stopping and checkpointing select the weights with the best validation loss.

## Recurrent sentiment

Train-only TextVectorization builds a 9,000-token vocabulary and yields integer token sequences truncated or padded to 60 positions. The embedding layer maps tokens to 32-dimensional trainable vectors. Simple RNN updates a recurrent state at every token. LSTM uses gates and a cell state to carry information over longer stretches and reduce vanishing-gradient pressure. Softmax yields three sentiment scores and sparse categorical cross-entropy accepts integer class indices.

## Evaluation and deployment

The training runs used a 10-epoch cap and batch size 128. Compare the [ANN classification notebook](../notebooks/07_ann_classification.ipynb), [ANN regression notebook](../notebooks/08_ann_regression.ipynb), and [recurrent model notebook](../notebooks/11_rnn_lstm_sentiment.ipynb) for training curves, test data, and comparisons with classical methods. The spending ANN was close to the median baseline. The churn ANN improved held-out average precision relative to the selected classical model by about 0.010. Both recurrent sentiment models scored below the strongest classical model on this run.

Serve using the saved `.keras` file. For tabular models, load the referenced fitted Joblib transformer. For recurrent models, apply the same text normalization used in training and reconstruct the vectorizer from its checksum-verified UTF-8 vocabulary. CPU runtimes support local training and serving. An autoencoder is a possible extension when a suitable representative population and reviewed anomaly outcomes are available.
