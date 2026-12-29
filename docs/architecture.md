# Architecture

OrderFlow uses one Python application package across four processes. Each entry point resolves an organization and an authorized actor before touching business data. Separate processes let imports, reminders and bot updates run independently of the web request that started a workflow.

```mermaid
flowchart LR
    Browser --> Web["Next.js workspace"]
    Web --> API["FastAPI /api/v1"]
    Telegram --> Bot["Aiogram polling or webhook"]
    API --> Simulator["Demo bot simulator"]
    Simulator --> Dialog["Shared dialogs"]
    Bot --> Dialog
    Dialog --> Domain["Python domain services"]
    API --> Domain
    Scheduler --> Domain
    Worker --> Domain
    Domain --> PG[("PostgreSQL")]
    PG --> Queue["Outbox rows"]
    Queue --> Worker
    Bot --> Redis[("Redis")]
    API --> Redis
    Worker --> Channels["SMTP and Telegram"]
    Worker --> CRM["Local CRM or Bitrix24"]
    Domain --> Provider["Rules or model API"]
```

## Boundaries

| Component | Responsibility |
|---|---|
| [Web](../frontend/src) | Forms, navigation, query state, translation and same-origin API relay |
| [HTTP](../backend/app/api) | Session and CSRF checks, validation errors, request limits, health and metrics |
| [Services](../backend/app/modules) | Role and object checks, pricing, availability, approvals, reports and adapter contracts |
| [Bot](../backend/app/bot) | Redis dialog state, update receipts, callback validation and role-specific interactions |
| [Workers](../backend/app/workers) | Durable job processing, retry, scheduled reminders and daily summaries |
| [Database](database.md) | Business records, financial entries, binary attachments, audit, import staging and job state |

## Commit and recovery

The HTTP transaction ends before sending the response. A domain operation can persist changes, a subject audit entry and outbox work in the same PostgreSQL transaction. The worker selects available jobs under row locks with `SKIP LOCKED`. Delivery attempts carry a tenant key. Import checkpoints and CRM attempt numbers reject obsolete work. Redis supports short-lived counters, dialog state and process heartbeats. A Redis restart cannot erase the PostgreSQL outbox.

External providers cannot share the database transaction. A lost acknowledgement can require reconciliation. Check the CRM origin and job history before replaying a failed write. Review SMTP and Telegram delivery logs for ambiguous results. Order creation uses a separate request key and version checks protect later mutations.

## Operations

Start from [configuration](configuration.md) and [deployment](deployment.md). The migration service waits for PostgreSQL and Redis. Application containers wait for successful migration. In demo mode migration also loads synthetic records. Use `/health/live` for liveness, `/health/ready` for dependency checks and the protected `/metrics` endpoint for HTTP, queue and import measures. Use a request ID to correlate errors without logging payloads.

See [decisions](architecture-decisions.md), [permissions](permissions.md), [business rules](business-rules.md), [Telegram](telegram-bot.md), [imports](data-import.md), [lead review](ai-integration.md) and [CRM synchronization](bitrix24.md).
