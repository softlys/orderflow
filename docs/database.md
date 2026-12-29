# PostgreSQL data model

The schema lives in [Alembic migrations](../backend/migrations/versions). The [model registry](../backend/app/db/registry.py) collects the shared models and the integration tables for migration checks. This page describes the persisted model and the invariants that matter when adding a query or a new import.

## Relationships

The diagram shows the core foreign keys. Most boxes also reference `organizations` through `org_id`. These repeated ownership edges are omitted for clarity. A membership is one person's role in one organization. A customer can order without having a login.

```mermaid
erDiagram
    organizations ||--o{ memberships : contains
    users ||--o{ memberships : joins
    users ||--o{ login_attempts : records
    memberships ||--o{ sessions : authenticates
    memberships o|--o{ invitations : links
    customers o|--o| memberships : binds
    memberships o|--o{ customers : manages
    customers ||--o{ orders : places
    memberships o|--o{ orders : fulfills
    categories ||--o{ equipment : classifies
    orders ||--|{ order_items : quotes
    equipment ||--o{ order_items : identifies
    orders ||--o{ reservations : books
    equipment ||--o{ reservations : allocates
    equipment ||--o{ inventory_movements : tracks
    orders o|--o{ inventory_movements : explains
    orders ||--o{ order_status_history : changes
    orders ||--o{ payments : accounts
    orders o|--o{ tasks : generates
    memberships ||--o{ tasks : handles
    memberships ||--o{ notifications : receives
    memberships ||--o{ import_jobs : submits
    import_jobs ||--o{ import_rows : stages
    import_jobs ||--o{ import_issues : diagnoses
    customers o|--o{ leads : requests
    leads ||--o| ai_extractions : suggests
    orders o|--o| leads : converts
    customers ||--o{ crm_contacts : maps
    crm_contacts ||--o{ crm_deals : owns
    orders ||--o{ crm_deals : maps
    orders ||--o{ sync_jobs : synchronizes
```

## Table guide

| Area | Tables and responsibilities |
|---|---|
| Identity | `users` holds globally unique email and password hash. `login_attempts` records authentication activity. `organizations` holds currency, time zone, organization settings and feature switches. `memberships` binds user, role, optional customer and Telegram identity, shift, availability and preferences. `sessions` stores hashes, expiry and revocation. `invitations` tracks expiring, single-use token hashes by purpose. |
| Customer records | `customers` holds contact details, source, manager, addresses, tags and activity. A merged record points to the surviving customer through `merged_into`. |
| Catalog | `categories` groups `equipment`. Each equipment row describes a SKU, rates, deposit, quantity, damage, service status and optional serial number. |
| Orders | `order_counters` allocates a sequence per organization and local year. `orders` holds the request, financial balances, dates, version, status and duplicate reference. `order_items` stores the agreed name, SKU, rates, deposit, price and quantity. `order_status_history` records state, actor and reason over time. |
| Fulfilment | `reservations` follows each line from reservation through issue and return or cancellation. `inventory_movements` explains stock events, including partial returns and damage. `tasks` has one assignee, an optional order, a checklist, version and rework count. |
| Money | `payments` records positive values with a type that determines the sign. Voids retain the entry and reason. The order stores the reconciled net balances for reads. |
| Activity | `comments`, `attachments` and `audit_logs` identify a parent by `entity` and `entity_id`. Attachment content lives in PostgreSQL. `notifications` tracks recipient, visibility and read state. |
| Reliability | `idempotency_keys` maps scoped request fingerprints to resource IDs. `telegram_receipts` records consumed updates. `outbox_events` stores pending work, attempts, next availability, status and failure class. |
| DataBridge | `import_templates` stores field mappings. `import_jobs` tracks preview, confirmation, revision and counters. `import_rows` retains raw and normalized values by row number. `import_issues` identifies a specific field, error and suggestion. |
| LeadPilot | `leads` stores source text, customer, manager, draft reply and optional converted order. `ai_extractions` records structured output and provider usage. `ai_usage` aggregates calls and tokens by organization and day. |
| CRM | `crm_connections` stores per-provider mappings and sync choices. `crm_contacts` and `crm_deals` map local records to provider IDs. `sync_jobs` records direction, event key, attempts and result. |

## Keys and integrity

* Business rows use UUID primary keys and organization ownership. The [base classes](../backend/app/db/base.py) provide creation and update timestamps. Money uses `NUMERIC(18,2)`. Rental boundaries are calendar dates. Event timestamps are time-zone aware. The [connection configuration](../backend/app/db/session.py) sets UTC, a 30-second statement timeout and a six-second lock timeout.
* A unique pair of `org_id` and `user_id` permits one membership per organization. Non-null Telegram and customer links are unique among memberships of that organization. Global login identity remains independent of organization-specific roles.
* Composite foreign keys such as `orders(org_id, customer_id) → customers(org_id, id)` reject cross-organization references. Service queries must still filter by `org_id`. Polymorphic references and the single-column duplicate-order link depend on scoped application lookups. The schema uses application-level access checks without PostgreSQL row-level security.
* Equipment SKU and populated serial number are unique within an organization. Each order has at most one line and one reservation per equipment ID. This uniqueness cannot detect overlapping intervals across orders. Equipment locks and the [capacity calculation](business-rules.md#inventory-capacity) protect that case.
* Order numbers and populated CRM IDs are unique per organization. External order and lead IDs are unique within each organization and source. CRM contact and deal mappings are unique per provider and local record, and also per provider and external ID, within the organization.
* A unique `(org_id, scope, key)` prevents duplicate command claims. Notifications use `(org_id, member_id, key)`, outbox work uses `(org_id, key)` and Telegram updates use `(org_id, bot_id, event_id)`. These keys protect different stages of delivery.

## Safe inspection

From `backend/` with a configured disposable PostgreSQL database, use `alembic upgrade head`, `alembic current` and `alembic check`. Use the migration history for schema changes. Restrict demonstration data to an isolated demo environment. A backup contains customer details, staged spreadsheet fields and binary attachments, so restrict access to the dump as carefully as to the database.

These read-only checks take an organization UUID as a `psql` variable. For example, pass `-v org_id=...` when connecting. An empty first result means that the stored balances match the non-void ledger. The second query shows outstanding physical loans, including overdue items.

```sql
WITH ledger AS (
    SELECT order_id,
           sum(CASE kind WHEN 'payment' THEN amount WHEN 'refund' THEN -amount ELSE 0 END) AS paid,
           sum(CASE kind WHEN 'deposit' THEN amount WHEN 'deposit_return' THEN -amount ELSE 0 END) AS held
    FROM payments
    WHERE org_id = :'org_id' AND NOT voided
    GROUP BY order_id
)
SELECT o.number, o.paid, o.deposit_held, l.paid AS calculated_paid, l.held AS calculated_held
FROM orders AS o
LEFT JOIN ledger AS l ON l.order_id = o.id
WHERE o.org_id = :'org_id'
  AND (o.paid <> coalesce(l.paid, 0) OR o.deposit_held <> coalesce(l.held, 0));

SELECT equipment_id, sum(quantity - returned) AS outstanding
FROM reservations
WHERE org_id = :'org_id' AND status = 'issued'
GROUP BY equipment_id
ORDER BY equipment_id;
```

These checks inspect present balances. The [ledger service](../backend/app/modules/orders/payments.py) also validates every intermediate balance in posting order.
