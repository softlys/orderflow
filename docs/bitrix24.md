# CRM and Bitrix24

OrderFlow ships with a database-backed local CRM. It projects contacts and deals into the selected organization and allows a local stage edit for demonstrations. Real Bitrix24 requires a separate deployment and explicit operator configuration. The integration uses a cloud portal with a supported HTTPS host. Self-hosted or arbitrary webhook hosts are outside this adapter's scope.

```mermaid
flowchart TD
    Order["Manual sync or opted-in order change"] --> Job["Tenant sync job"]
    Job --> Adapter{"Provider"}
    Adapter -->|Local| Projection["Local contact and deal records"]
    Adapter -->|Bitrix24| Worker["Outbox worker"]
    Worker --> Contact["Look up or save contact"]
    Contact --> Deal["Reconcile deal by origin, then save"]
    Deal --> Projection
    Worker -->|Transient error| Retry["Bounded delayed retry"]
    Retry --> Job
    Event["Portal event"] --> Validate["Verify token, portal and timestamp"]
    Validate --> Read["Fetch deal through REST"]
    Read -->|Unlinked| Lead["LeadPilot review"]
    Read -->|Linked| State["Validate mapped order transition"]
```

## Outbound setup

1. Use a test portal, a dedicated integration account and the minimum necessary CRM permissions to read fields and find, create and update contacts and deals. Create an incoming portal webhook for the account. Treat the full webhook address as a credential.
2. In private server configuration set `CRM_PROVIDER=bitrix24`, `BITRIX24_ORG_ID` to the intended organization UUID, and `BITRIX24_WEBHOOK` to the incoming REST base address. Use HTTPS with the exact cloud hostname and REST path supplied by the portal. Do not append a method, query, port or fragment.
3. Restart the API and worker. Ensure CRM is enabled for the organization. A different tenant cannot use these credentials. Demo mode supports local or disabled integrations only.
4. As owner or administrator run `POST /api/v1/integrations/crm/test`. Inspect the result before enabling automatic synchronization. Configure the stage map, optional responsible portal user ID and custom fields with `PUT /api/v1/integrations/crm`.
5. Sync a synthetic order using `POST /api/v1/integrations/crm/sync` with an order_id. Inspect the jobs and deals endpoints below the same path prefix. Verify customer identity, amount, currency, comments, stage and ownership directly in the test portal. Repeat the sync and check that the external deal ID stays the same.

Custom field inputs are number, address, start_date, end_date and source. Each maps to a distinct portal field identifier such as `ufCrm123`. Stage codes depend on the target pipeline. Several default internal states map to EXECUTING. A remote stage change must resolve to one internal state for inbound synchronization. Use distinct stage codes for transitions you want to receive.

## Receiving portal events

Configure a separate outgoing portal webhook for ONCRMDEALADD and ONCRMDEALUPDATE. Point it at the deployment's public HTTPS path `/api/v1/integrations/bitrix24/events`. Set BITRIX24_EVENT_TOKEN and BITRIX24_MEMBER_ID on the server. Keep clocks synchronized. Accept only the configured portal domain, application token, member ID, valid deal ID and a timestamp within five minutes. Event handling reads form fields and queues the ID. The worker retrieves the actual deal through authenticated REST.

An unlinked deal creates a reviewable inquiry when LeadPilot is enabled. Confirming it attaches the order to the original deal. A linked deal can request a legal stage transition. Ambiguous stages require review. Inbound processing suppresses automatic echo back to the same portal.

## Recovery

- Inspect `GET /api/v1/integrations/crm/jobs?status=failed` and review the remote state before `POST /api/v1/integrations/crm/jobs/{id}/retry`.
- The worker considers HTTP 429 and temporary errors for delayed retry, including Retry-After. A retry cycle has five attempts. Resolve non-transient errors such as permission or mapping problems before retrying.
- The [adapter](../backend/app/modules/crm/bitrix24.py) searches by origin before creating a deal. After a lost response it reconciles the remote record on the next attempt. Contact matching also checks existing communication details. Verify ambiguous contacts manually.
- Restrict outbound network access to the approved portal. The adapter checks cloud hostnames and public DNS addresses. Rotate a disclosed webhook immediately. Never include secret URLs in issue reports.

The [HTTP contract suite](../backend/tests/test_crm_bitrix24.py) exercises simulated portal responses. Successful contract tests do not establish live portal connectivity. See [provider interface](../backend/app/modules/crm/providers.py) for extending the integration.
