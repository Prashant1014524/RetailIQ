# Data dictionary and provenance

Use a stable dataset ID in every ingestion run, analytical output and model artifact. Record the source revision, raw checksum and release metadata separately so a new release can be identified without pretending its IDs link to another source.

## A · `shopping_snapshot`

Local CSV `data/raw/customer_shopping_behavior.csv`. The immediate source is the file in Arsh Tiwari’s reference project at commit `c606faea65e2a825d1eb154335f3d5a9dcae209e`. The repository describes these data as simulated. The originating dataset publisher and any separate dataset license were not verified for these exact CSV bytes. The repository MIT notice covers its software and documentation. Keep the raw CSV local pending source license confirmation. [Pinned CSV](https://github.com/ArshTiwari2004/customer-trends-data-analysis-SQL-Python-PowerBI/blob/c606faea65e2a825d1eb154335f3d5a9dcae209e/customer_shopping_behavior.csv) · [MIT notice](https://github.com/ArshTiwari2004/customer-trends-data-analysis-SQL-Python-PowerBI/blob/c606faea65e2a825d1eb154335f3d5a9dcae209e/LICENSE.md)

| Source field | Proposed normalized field | Type and meaning |
| --- | --- | --- |
| Customer ID | customer_id | Positive integer, unique ID within snapshot |
| Age | age | Integer years |
| Gender | gender | Source demographic category |
| Item Purchased | item_purchased | Item name for the observed purchase |
| Category | category | Merchandise category |
| Purchase Amount (USD) | purchase_amount_usd | Positive decimal, observed purchase amount in USD |
| Location | location | US state label |
| Size | size | Product size label |
| Color | color | Product color label |
| Season | season | Categorical season of purchase |
| Review Rating | review_rating | Nullable decimal on a 1–5 scale |
| Subscription Status | is_subscribed | Boolean from Yes/No |
| Shipping Type | shipping_type | Fulfillment option |
| Discount Applied | discount_applied | Boolean from Yes/No |
| Promo Code Used | promo_code_used | Boolean from Yes/No |
| Previous Purchases | previous_purchases | Nonnegative integer, supplied prior count |
| Payment Method | payment_method | Payment instrument |
| Frequency of Purchases | purchase_frequency | Supplied frequency category |

If a days proxy is useful, map Weekly → 7, Bi-Weekly and Fortnightly → 14, Monthly → 30, Quarterly and Every 3 Months → 90, and Annually → 365. These values encode category spacing approximately. Keep the original label. For analysis of ratings use observed values by default and label any feature-level imputations.

## B · `online_retail_ii`

UCI Online Retail II by Daqing Chen is published under CC BY 4.0. The ingested archive has 1,067,371 source lines and 1,033,036 processed lines after collapsing exact business-field duplicates. It covers December 2009 through December 2011 from a UK-based online retailer. The archive SHA-256 is `572e36277c2390fbfde10664750731e0a86f55e33470d91919085f0408e67bfb`. [UCI data card and download](https://archive.ics.uci.edu/dataset/502/online+retail+ii) · [Dataset DOI](https://doi.org/10.24432/C5CG6D)

Source fields describe invoice number, stock code, description, quantity, invoice date, unit price in sterling, customer ID and country. Preserve IDs as source-local codes. Check sheet headers, invoice collisions, cancellation prefixes, negative quantities, nonpositive prices, missing customer IDs and date coverage. Keep unidentified purchases available for eligible invoice-level analytics while excluding them from customer histories. Document purchase, cancellation and return policies before computing metrics.

For churn, use 180 days of purchase history and 90 days of future follow-up. Define a positive label as zero eligible purchases in the follow-up. Features use the half-open interval ending at the scoring cutoff. Labels use the half-open interval starting at the cutoff. Verified label coverage spans cutoffs on 1 June 2010, 1 September 2010, 1 December 2010 and 1 April 2011. Recurring customer IDs are allowed across these chronological snapshots. Inference at the archive cutoff on 10 December 2011 has no held-out outcomes.

## C · `womens_clothing_reviews`

Nicapotato’s Women’s E-Commerce Clothing Reviews dataset is listed as CC0 on Kaggle. The ingested archive contains 23,486 rating records. The supervised corpus contains 22,634 unique normalized documents with consistent proxy labels. The archive SHA-256 is `6c1046fecda157adb083485fae9e219d4f76de68d26904c01e4a39b8fa8b9ecf`. [Kaggle data card and download](https://www.kaggle.com/nicapotato/womens-ecommerce-clothing-reviews)

Use the review body as model input. Map ratings 1–2 to negative, 3 to neutral and 4–5 to positive as proxy labels. Group repeated text ahead of the split so one copy cannot leak into another split. Keep rating, recommendation and feedback fields out of text features. Clothing ID is local to this corpus, and the listed schema lacks review dates, customer IDs and verified complaint labels.

## Dataset boundaries

Dataset A provides simulated shopping records in USD, B provides UK retailer transactions in GBP, and C provides anonymized apparel review text. Customer, product and row IDs are scoped to their source. Revenue, cohort metrics and model comparisons must retain their dataset, units, target definition and evaluation split.
