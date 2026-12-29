# HTTP guide

Run the [Postman collection](../examples/OrderFlow.postman_collection.json) in order on a fresh demo. It creates a customer and an order. Keep cookies enabled and avoid syncing temporary variables to shared workspaces. In local mode browse [Swagger](http://localhost:8000/docs) or [ReDoc](http://localhost:8000/redoc). Production disables schema publication.

Use `/api/v1`. POST JSON to /auth/login with email and password or use /auth/demo with role=owner in demo. Keep the of_session and of_csrf cookies and include the value of of_csrf in X-CSRF-Token for subsequent writes. Refresh and switch rotate both. X-Org-ID can detect stale tabs.

| Path | Operation |
|---|---|
| /auth/me, /auth/sessions, /auth/logins | Current identity, sessions and log |
| /organizations/current, /employees | Organization settings, shifts and load |
| /customers, /customers/{id}/duplicates | Customer creation and review |
| /equipment, /equipment/{id}/availability | Stock and dates, start inclusive and end exclusive |
| /orders/quote, /orders | Price preview and create |
| /orders/{id}/transition, /orders/{id}/assign | Send current version plus status or assignee_id |
| /orders/{id}/payments | Payment, refund or deposit entry |
| /rentals/{id}/extend, /rentals/{id}/return | Period change or quantities returned |
| /tasks, /activity/{entity}/{id} | Work and discussions |
| /imports/preview, /leads, /integrations/crm/deals | Automation |
| /analytics, /exports/orders?format=xlsx | Metrics and download |

List responses contain items, total, page and page_size. Use page, size (1–100), q and endpoint-specific filters. Monetary values are decimal strings. Order creation and payment recording require an Idempotency-Key. Generate it once for a logical operation and retain it across retries. A stale version returns 409. Fetch the latest data before deciding whether to repeat. Errors carry an error code, message and request_id. Health endpoints live outside the version prefix.
