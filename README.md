<img src="frontend/public/orderflow.svg" width="56" alt="OrderFlow">

# OrderFlow — Business Automation Platform

[![Verification](https://github.com/softlys/orderflow/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/softlys/orderflow/actions/workflows/ci.yml) · [English](README.md) · [Русский](README.ru.md)

Run a rental desk from the first customer message to the last item returned. OrderFlow brings orders, team dispatch, spreadsheet intake and CRM review into a shared workspace.

![Rentora dashboard](docs/screenshots/dashboard.png)

## Try the demo

Rentora is a fictional equipment company. The demo creates two isolated workspaces, six months of activity, 646 orders and 571 tasks. It requires no paid APIs. Install Docker with Compose v2 and Python 3. On Windows replace `python3` with `py -3.12`.

~~~sh
git clone https://github.com/softlys/orderflow.git
cd orderflow
python3 scripts/setup.py
docker compose up --build -d
docker compose ps -a
~~~

Open [the workspace](http://localhost:3000), choose the owner and click **Войти в демо**. The language switch is in the top bar. The [role guide](docs/demo-guide.md) lists all local logins. The setup script generates private credentials in .env. Keep demo mode local.

[API](http://localhost:8000/docs) · [ReDoc](http://localhost:8000/redoc) · [Mailpit](http://localhost:8025) · [Walkthrough](docs/demo-script.md)

## Follow one order

1. **OrderFlow.** Create a customer, quote a rental, review potential duplicates and confirm stock. Dispatch by shift or choose a person manually. Record partial returns, damage, refunds and deposits separately.
2. **DataBridge.** Drop a [sample workbook](examples/customers_errors.xlsx), check headers and download row errors before committing valid records. [Import guide](docs/data-import.md)
3. **LeadPilot.** Extract quantities and dates, resolve ambiguous details and approve a draft. The local rule engine is deterministic. A manager decides whether to create the order and sync a deal.
4. **Operations.** Review scheduled alerts, task checks, revenue and utilization. Export filtered workbooks or CSV.

## Workspace

| [Orders](docs/screenshots/orders.png) | [Kanban](docs/screenshots/kanban.png) |
|---|---|
| ![Orders](docs/screenshots/orders.png) | ![Kanban](docs/screenshots/kanban.png) |
| [DataBridge](docs/screenshots/databridge.png) | [LeadPilot](docs/screenshots/leadpilot.png) |
| ![Import](docs/screenshots/databridge.png) | ![Inquiry](docs/screenshots/leadpilot.png) |

[Details](docs/screenshots/order-details.png) · [Customers](docs/screenshots/customers.png) · [Inventory](docs/screenshots/inventory.png) · [Analytics](docs/screenshots/analytics.png) · [Dark](docs/screenshots/dark.png) · [Mobile](docs/screenshots/mobile-light.png)

## Design

~~~mermaid
flowchart LR
  Web[Next.js] --> API[FastAPI]
  API --> Core[Domain services]
  Bot[Aiogram] --> Core
  Core --> DB[(PostgreSQL)]
  Bot --> R[(Redis)]
  API --> R
  Cron[Scheduler] --> DB
  DB --> Worker[Outbox worker]
  Worker --> Core
  Worker --> CRM[CRM and notifications]
~~~

The Python 3.12 modular monolith uses FastAPI, Pydantic, SQLAlchemy, asyncpg, PostgreSQL and Alembic. Redis holds short-lived state. Aiogram, the API, worker and scheduler run independently. The Next.js App Router client uses React, TypeScript, Tailwind, TanStack and Recharts.

| Directory | Contents |
|---|---|
| backend/app | API, shared modules, bot, workers and demo |
| backend/migrations | Alembic schema |
| frontend/src | Workspace, language and theme |
| scripts, infrastructure | Local setup, recovery and Caddy |
| docs, examples | Operator guides and synthetic data |

[Architecture](docs/architecture.md) · [Schema](docs/database.md) · [Lifecycle](docs/order-lifecycle.md) · [Rules](docs/business-rules.md) · [Permissions](docs/permissions.md)

## Connect and verify

Use a separate non-demo database for external services. Configure the [environment](docs/configuration.md), register an owner and bind credentials to that organization.

- [Telegram](docs/telegram-bot.md) uses TELEGRAM_TOKEN and TELEGRAM_ORG_ID. Use polling locally and a protected HTTPS webhook in production.
- [AI](docs/ai-integration.md) accepts local, disabled, openai or anthropic. Supply the corresponding key and AI_ORG_ID for external inference.
- [Bitrix24](docs/bitrix24.md) uses a cloud webhook, organization binding and reviewed stage mapping.
- [REST](docs/api.md) includes a [Postman collection](examples/OrderFlow.postman_collection.json). See [tests](docs/testing.md), [acceptance](docs/acceptance-report.md) and [security](SECURITY.md).

## Deployment and limits

Read [deployment](docs/deployment.md), [recovery](docs/backup-restore.md) and [customization](docs/customization.md). Stop the demo with `docker compose down`. The external adapters require validation with your own sandbox credentials. Before onboarding customers, review file scanning, retention, access policies, capacity and incident response. Payment entries are bookkeeping records. No bank transfer is performed.

Independent portfolio project by [softlys](https://github.com/softlys). [All rights reserved](NOTICE.md). See [commercial adaptation](docs/commercial-use.md) and [portfolio material](docs/portfolio.md).
