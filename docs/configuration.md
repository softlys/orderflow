# Configuration reference

Run `python scripts/setup.py` from the root once. It creates a private .env with separate random values. Existing files are preserved. Recreate application containers after edits. The Compose file builds DATABASE_URL and REDIS_URL using the generated hex credentials.

| Group | Settings |
|---|---|
| Environment | APP_ENV is demo, local, test or production. APP_URL is the exact browser origin without a trailing slash. Production requires HTTPS. |
| Database | POSTGRES_DB must end in _demo in demo mode. Use distinct volumes and credentials per environment. Changing a password in .env alone does not rotate a running PostgreSQL role. |
| Session | SESSION_HOURS defaults to 12. REGISTRATION_ENABLED gates creation of new organizations. Set it to false after enrollment. |
| Mail | SMTP_HOST, SMTP_PORT, SMTP_STARTTLS, SMTP_USERNAME, SMTP_PASSWORD, SMTP_SENDER. Local mail goes to Mailpit. Production requires STARTTLS. |
| Bot | TELEGRAM_TOKEN, TELEGRAM_ORG_ID. Add TELEGRAM_WEBHOOK_URL and TELEGRAM_WEBHOOK_SECRET for production. |
| Extraction | AI_PROVIDER accepts local, disabled, openai or anthropic. AI_ORG_ID limits external providers. OPENAI_API_KEY and ANTHROPIC_API_KEY select credentials. AI_DAILY_LIMIT defaults to 100. |
| CRM | CRM_PROVIDER accepts local, disabled or bitrix24. Set BITRIX24_ORG_ID and BITRIX24_WEBHOOK. Incoming events also use BITRIX24_EVENT_TOKEN and BITRIX24_MEMBER_ID. |
| Operations | METRICS_TOKEN is a bearer credential. SENTRY_DSN is optional. WORKER_ATTEMPTS controls the retry budget. |
| Demo | DEMO_PASSWORD is generated for local role accounts. Buttons work without viewing the password. Remove this setting entirely outside demo. |

For a fresh non-demo environment use a separate compose project name, an empty database named orderflow, APP_ENV=local and no DEMO_PASSWORD. Register an owner. Configure each tenant's feature switches, currency and time zone before the first order.
