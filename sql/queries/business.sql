-- 1. Where does observed snapshot revenue concentrate across age and gender?
SELECT age_group, gender, count(*) AS customers, sum(purchase_amount_usd) AS revenue
FROM bi.shopping_fact GROUP BY age_group, gender ORDER BY revenue DESC;

-- 2. Which merchandise categories have the highest recorded sales?
SELECT category, sum(revenue) AS revenue, dense_rank() OVER (ORDER BY sum(revenue) DESC) AS sales_rank
FROM bi.product_performance GROUP BY category ORDER BY sales_rank, category;

-- 3. Compare observed spend for discounted and full-price observations.
SELECT discount_applied, count(*) AS observations, avg(purchase_amount_usd) AS average_spend
FROM bi.shopping_fact GROUP BY discount_applied;

-- 4. Compare spend and denominators for subscribers and non-subscribers.
SELECT subscription_status, count(*) AS customers, avg(purchase_amount_usd) AS average_spend,
       sum(purchase_amount_usd) AS revenue
FROM bi.shopping_fact GROUP BY subscription_status;

-- 5. Which customers are tied for the largest observed purchases?
WITH ranked AS (
    SELECT customer_id, purchase_amount_usd,
           rank() OVER (ORDER BY purchase_amount_usd DESC) AS spend_rank
    FROM bi.shopping_fact
)
SELECT * FROM ranked WHERE spend_rank <= 10 ORDER BY spend_rank, customer_id;

-- 6. Which products have the highest rating among products with 30 or more ratings?
SELECT item_purchased, average_rating, rating_count FROM bi.product_performance
WHERE rating_count >= 30 ORDER BY average_rating DESC, rating_count DESC, item_purchased LIMIT 10;

-- 7. Which payment methods occur most often?
SELECT payment_method, count(*) AS purchases FROM bi.shopping_fact GROUP BY payment_method
ORDER BY purchases DESC, payment_method;

-- 8. How does a simple purchase-history band contribute to snapshot revenue?
WITH bands AS (
    SELECT CASE WHEN previous_purchases <= 1 THEN '1 or fewer'
                WHEN previous_purchases <= 10 THEN '2–10' ELSE '11+' END AS history_band,
           purchase_amount_usd
    FROM bi.shopping_fact
)
SELECT history_band, count(*) AS observations, sum(purchase_amount_usd) AS revenue
FROM bands GROUP BY history_band ORDER BY revenue DESC;

-- 9. Among identified historical customers, how many have repeated eligible purchases?
WITH buyers AS (
    SELECT customer_id, count(*) AS invoices
    FROM bi.retail_invoice_totals WHERE customer_id IS NOT NULL GROUP BY customer_id HAVING count(*) >= 1
)
SELECT count(*) AS buyers, count(*) FILTER (WHERE invoices > 1) AS repeat_buyers,
       avg((invoices > 1)::int) AS repeat_buyer_share
FROM buyers;

-- 10. Which products appear in the most snapshot purchases within each category?
WITH ranked AS (
    SELECT category, item_purchased, purchases,
           row_number() OVER (PARTITION BY category ORDER BY purchases DESC, item_purchased) AS category_rank
    FROM bi.product_performance
)
SELECT * FROM ranked WHERE category_rank <= 3 ORDER BY category, category_rank;
