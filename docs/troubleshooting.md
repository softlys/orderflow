# Troubleshooting

| Symptom | Check |
|---|---|
| Empty dashboard | Check APP_ENV, selected organization, date range and migration logs. Seed only a dedicated demo. |
| 403 after switching tabs | Reload the tab to refresh membership and CSRF state. |
| 409 on confirmation | Refresh the version, check the duplicate flag, outstanding returns and availability for every requested day. |
| Import stays queued | Inspect worker logs, Redis heartbeat, author membership and failed outbox rows. |
| Recovery email missing | Check Mailpit locally and the worker's auth.reset results. Verify SMTP credentials outside demo. |
| Missing Telegram process | A missing token exits normally. Demo offers a simulator. Production requires a secret and HTTPS webhook. |
| Build cannot reach registries | Check package registry and Docker registry access, then repeat the frozen install. |
| Missing ICU collation | Use the PostgreSQL 17 Debian image with ICU support for Unicode searches. |
