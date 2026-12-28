# Trust boundaries

- Argon2id verifies passwords. The backend stores digests of opaque sessions and single-use links. Refresh rotates the cookie. Password changes revoke sessions.
- HttpOnly protects the session. A second cookie is echoed in X-CSRF-Token and checked against the session record. Origin checks and JSON-only enrollment endpoints restrict browser requests. Production requires secure cookies.
- Session membership identifies the tenant. X-Org-ID only detects stale UI state. Tenant-scoped queries, object checks and composite foreign keys protect related rows. The application uses a shared schema and does not rely on PostgreSQL row-level security.
- Uploads have limits. Documents are stored as bytes and downloaded as attachments by UUID after reauthorization. PDF envelope checks do not replace malware scanning. Add scanning, quarantine and retention policies before accepting untrusted client documents.
- CRM and model credentials belong to server configuration. Only enable reviewed destinations and add egress restrictions. Local demo uses fictional people and sandbox adapters.
- An external delivery could succeed just before a worker crash. Reconcile ambiguous provider acknowledgements before replaying a failed operation. Set up alerting on failed outbox rows.
- Review account enumeration, per-IP throttling behind proxies, privileged role changes and incident response with the deployment operator. Add MFA or an organizational identity provider for sensitive deployments.

See [security policy](../SECURITY.md) for dependency review.
