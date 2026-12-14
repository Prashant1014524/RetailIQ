# RetailIQ in Power BI

RetailIQ supplies verified PostgreSQL analytical views and [DAX measures](measures.dax). Use Power BI Desktop to assemble and save the report for the environment that will own the connection.

1. Start the Compose stack and run `docker compose exec api alembic upgrade head`.
2. Run `docker compose exec api python -m retailiq.db all`. Repeat after ingesting or training a new release.
3. In Power BI Desktop, use **Get data → PostgreSQL database**. Enter `localhost:55432` and database `retailiq`. Authenticate with a PostgreSQL login. For a shared report, grant its login `CONNECT` on the database, `USAGE` on schema `bi`, and `SELECT` on the specific reporting views.
4. Use Import for a reproducible portfolio refresh. Load `bi.shopping_fact`, `bi.retail_invoice_totals`, `bi.segment_observations`, and `bi.churn_scores`. The DAX names assume you rename those tables to their unqualified view names. [Microsoft PostgreSQL connector instructions](https://learn.microsoft.com/en-us/power-query/connectors/postgresql#connect-from-power-query-desktop)
5. Create measures from [measures.dax](measures.dax), apply the correct currency format, and keep cross-dataset visual interactions separate. For historical repeat rate, exclude invoice rows without a customer ID.

| Report page | Visuals and filters |
| --- | --- |
| Executive overview | KPI cards for USD snapshot revenue, customers, average purchase, observed rating, subscription share and discount share. Product category and season bars. Historical repeat rate on its own GBP retailer page or panel. |
| Customer analytics | Age bands, gender and location across recorded revenue and count. Add purchase-amount distribution, frequency label, and subscription status slicers. |
| Product analytics | Rank items by observed revenue, show average observed rating with rating count, season group and discount share. Item counts measure observations. |
| Customer intelligence | Show segment name, revenue contribution and counts from `segment_observations`. Use separate Online Retail II visuals for churn risk and historical purchase value. |

Verify the snapshot totals against the [quality report](../reports/shopping_snapshot_quality.json). Check that model views have rows after training and database synchronization. Refresh the source before publishing.
