CREATE VIEW bi.shopping_fact AS
SELECT o.*, c.age, c.gender, c.location, 'USD'::text AS currency
FROM shopping.observations o
JOIN shopping.customers c USING (dataset_id, checksum, customer_id)
JOIN catalog.releases r USING (dataset_id, checksum)
WHERE r.current_release;

CREATE VIEW bi.shopping_overview AS
SELECT dataset_id, currency, count(*) AS customers, sum(purchase_amount_usd) AS revenue,
       avg(purchase_amount_usd) AS average_spend, avg(review_rating) AS average_rating,
       count(review_rating) AS rated_records, avg(subscription_status::int) AS subscription_rate,
       avg(discount_applied::int) AS discount_rate
FROM bi.shopping_fact GROUP BY dataset_id, currency;

CREATE VIEW bi.product_performance AS
SELECT dataset_id, currency, category, item_purchased, count(*) AS purchases,
       sum(purchase_amount_usd) AS revenue, avg(review_rating) AS average_rating,
       count(review_rating) AS rating_count, avg(discount_applied::int) AS discount_rate
FROM bi.shopping_fact GROUP BY dataset_id, currency, category, item_purchased;

CREATE VIEW bi.retail_invoice_totals AS
SELECT l.dataset_id, l.invoice_no, l.customer_id, min(l.invoice_date) AS invoice_date,
       sum(l.quantity * l.unit_price) AS sales_gbp, count(*) AS line_count
FROM retail.invoice_lines l JOIN catalog.releases r USING (dataset_id, checksum)
WHERE l.eligible_purchase AND r.current_release
GROUP BY l.dataset_id, l.invoice_no, l.customer_id;

CREATE VIEW bi.review_overview AS
SELECT v.dataset_id, sentiment, count(*) AS reviews
FROM reviews.customer_reviews v JOIN catalog.releases r USING (dataset_id, checksum)
WHERE r.current_release GROUP BY v.dataset_id, sentiment;

CREATE VIEW bi.model_evaluation AS
SELECT m.model_id, m.version, m.dataset_id, m.checksum, m.manifest->>'category' AS category,
       m.manifest->>'split' AS split, m.manifest->'metrics' AS metrics
FROM catalog.model_registry m JOIN catalog.releases r USING (dataset_id, checksum)
WHERE r.current_release;
