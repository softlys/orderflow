# Working on OrderFlow

Read PROJECT_PLAN.md, IMPLEMENTATION_STATUS.md, docs/architecture-decisions.md and docs/acceptance-report.md before resuming work. Keep evidence and gaps current.

* Treat web, bot, workers, imports and CRM callbacks as transports into the same services. Keep prices and permissions server-side. Scope all business queries by organization, including joins, file access and background jobs.
* Use PostgreSQL for integration tests. Never migrate, clear, seed or restore a production database as part of testing. Confine synthetic customers and demo shortcuts to demo mode.
* Commit reviewed milestones using Conventional Commits. Never commit secrets, authentication state, downloaded binaries, database dumps or real personal data.
* Check changes with Ruff, MyPy, pytest, TypeScript, ESLint, Vitest, production builds and Playwright as appropriate. Record only executed checks. A mock checks a contract, not provider connectivity.
* Preserve the ownership notice. Do not publish a release until the acceptance gates have been reviewed.
