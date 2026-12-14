# Review intelligence pipeline

RetailIQ uses written reviews from the apparel corpus. It derives negative labels from stars 1–2, neutral from 3 and positive from 4–5. Rating and recommendation fields stay out of predictive inputs. The source data has a strong positive majority and no verified complaint-category labels or review dates.

1. Decode HTML escapes, remove markup and URLs, normalize case and whitespace, and convert negated contractions before tokenization.
2. Discard empty bodies. Group equivalent normalized text, discard groups with conflicting rating-derived labels, and keep one copy per remaining group.
3. Split the corpus into train, validation and test with stratification. Fit each vectorizer on training sentences. Compare word counts and TF-IDF with unigrams and bigrams.
4. Compare multinomial Naive Bayes, logistic regression and linear SVM with a majority-label baseline. Select among predictive classical candidates by validation macro-F1. Compare recurrent models on the exact same test reviews.
5. Fit NMF on TF-IDF to identify overlapping themes and LDA on token counts to learn topic proportions. The dashboard shows each method’s terms and representative body texts.

The selected sentiment model preserves surface words, including negation. [Notebook 09](../notebooks/09_nlp_preprocessing.ipynb) measures validation macro-F1 for optional content stopword filtering, Porter stemming, and WordNet lemmatization. Stopword filtering in topic modeling preserves terms such as *not*, *no*, and *never*. Inspect class support and neutral examples because star-based labels are proxies and can disagree with body text. Use topic examples for manual complaint review.
