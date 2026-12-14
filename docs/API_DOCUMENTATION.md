# RetailIQ API

Use the interactive OpenAPI interface at [localhost:8080/docs](http://localhost:8080/docs). The native development server listens on port 8000. Routes under `/api/v1` return JSON except the CSV export.

| Resource | Routes |
| --- | --- |
| System | `GET /health`, `GET /ready`, `GET /api/v1/capabilities` |
| Analytics | `GET /analytics/overview`, `/analytics/demographics`, `/analytics/revenue?by=category`, `/analytics/products`, `/analytics/discounts` |
| Customers | `GET /customers?offset=0&limit=25&search=&category=`, `GET /customers/{id}`, `GET /customers/export` |
| Segmentation and RFM | `GET /segments`, `GET /segments/{id}`, `POST /segments/predict`, `GET /rfm` |
| Inactivity and spending | `GET /churn/results?risk=High`, `POST /churn/predict`, `GET /spending/options`, `POST /spending/predict` |
| Anomalies | `GET /anomalies?method=isolation-forest`, `POST /anomalies/predict`, `PATCH /anomalies/{method}/{id}` |
| Reviews | `GET /sentiment/overview`, `POST /sentiment/predict`, `GET /reviews/topics?method=nmf`, `POST /reviews/classify` |
| Evaluation | `GET /models`, `GET /models/comparison`, `GET /models/{id}/metrics` |
| Data and recommendations | `GET /data/quality`, `GET /data/history`, `POST /data/upload`, `GET /recommendations` |

List endpoints with pagination return `items`, `total`, `offset`, and `limit`. The selected model is used unless the supported prediction request provides a valid `model_id`. The application checks saved artifact checksums and active dataset releases before serving predictions.

The request below scores an appraisal using the selected traditional review classifier by default.

```powershell
Invoke-RestMethod http://localhost:8080/api/v1/sentiment/predict -Method Post -ContentType 'application/json' -Body '{"text":"Soft fabric, but the fit was too small."}'
```

Administrative upload and anomaly status changes require the configured `X-Admin-Key` header. Upload accepts multipart field `file` with one compatible CSV up to 5 MB. Successful uploads create an active snapshot release, archive its bytes by hash, and invalidate predictions tied to a different release. Run offline training and refresh the database when the replacement should also appear in Power BI. Unavailable capabilities or incompatible artifacts return HTTP 503. Invalid request fields return 422, an unauthorized admin key returns 403, and an unsupported upload type returns 415.
