# Architecture decisions

## One transactional system

An async FastAPI application and a Telegram process call the same Python services. HTTP and bot code interpret their protocols. Services enforce the business rules in one explicit transaction. PostgreSQL owns state and money. Redis holds short-lived conversational data and rate-limit counters.

## Identity and tenancy

A person may hold multiple memberships. Sessions bind the person to one active membership. Roles and customer links belong to the membership. An object ID alone never conveys permission. Tenant-owned rows and jobs carry the organization key.

## Booking and money

A rental runs from pickup up to the return date, covering at least one local calendar day. Availability is the minimum free count across the whole interval. Writers take equipment locks in a stable order and recheck before saving. Decimal amounts and refundable deposits are accounted for separately.

## Delivery

Transactional outbox rows form a durable PostgreSQL job queue. Workers use row locks and skip locked jobs, with bounded retries and a terminal failure state. This avoids a separate publish step that can lose events after commit. External side effects require their own idempotency or reconciliation.

## External data

Synthetic integrations run locally without credentials. A model can propose a draft. Inventory, contact selection and order approval are controlled by the application. Spreadsheet headers are reviewed before processing.
