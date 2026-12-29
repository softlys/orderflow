# Adapting OrderFlow

1. **Identity.** Start a fresh non-demo environment. Set the organization name, HTTPS logo, accent, time zone and currency. Replace frontend/public/orderflow.svg for a separate branded build. Review contrast in both themes.
2. **Catalog.** Define categories and SKU naming, tax treatment, unit of time and serial tracking. Load a sample spreadsheet in validation mode. The shared catalog supports pooled stock and single serialized records.
3. **Sales.** Change the transition map in modules/orders/policy.py together with PostgreSQL checks, migration, Telegram labels and TypeScript status types. Add fields to the ORM, input validation, serialization allowlists, UI, export and audit. Keep pricing in orders/pricing.py.
4. **Roles.** Change core/access.py with the service-level ownership checks, menu visibility and negative tests. The seven built-in roles are code-defined. Shift selectors and assignment weights are in orders/assignment.py.
5. **Messaging.** Configure Telegram for one organization, change texts in app/bot and modules/orders/events.py, and check worker delivery on a private staging account. Set SMTP and a reminder interval.
6. **Integration.** Enable only the required feature switches. Configure field and stage mapping against a sandbox CRM. Add a CRMProvider implementation under modules/crm for another platform. Replace the AI provider with the same validated extraction contract and use a strict daily budget.
7. **Acceptance.** Test two organizations, simultaneous stock requests, paid and refunded orders, access revocation, provider downtime and a restore drill. Get formal sign-off on prices and workflow before migrating live data.
