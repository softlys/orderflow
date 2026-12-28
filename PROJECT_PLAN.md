# Delivery plan

Build one configurable business platform and use a rental company to demonstrate it. Each phase has a testable exit condition.

1. Establish an async Python environment, PostgreSQL, Redis and Alembic. Verify connectivity and a clean migration.
2. Enforce identities, organizations, active memberships, role and object permissions. Test cross-tenant read/write, session rotation and recovery.
3. Build customer, inventory, order, rental, payment and task services. Exercise real contention, idempotency, pricing, audit and transactional delivery.
4. Connect Telegram, DataBridge, LeadPilot and CRM to those services. Test with synthetic events, HTTP contracts, malformed spreadsheets and the local simulator.
5. Connect the Next.js workspace to the versioned API. Verify data, states, permissions, localization and responsive layouts.
6. Generate two isolated organizations and six months of reproducible records. Rehearse a customer demonstration and check data invariants.
7. Test the production builds, worker, scheduler, metrics, export and recovery in a separate database. Measure coverage. Inspect browser output at the six target sizes.
8. Complete bilingual guides, field mapping, business rules and portfolio material. Review the full Git history, publish and check remote files, CI and release eligibility.

Implementation and verification can overlap only where the shared contracts are stable. See [checklist](docs/acceptance-report.md) for the actual status.
