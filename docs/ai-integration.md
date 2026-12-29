# LeadPilot

LeadPilot turns a free-text inquiry into a reviewable proposal. An extraction is never an inventory commitment. A manager selects real customer and equipment IDs, checks the dates and submits a complete order form. Reservation still requires confirmation in the [order workflow](order-lifecycle.md).

```mermaid
flowchart TD
    Message["Web, Telegram or CRM message"] --> Config{"Provider for this tenant"}
    Config -->|Disabled| Manual["Manual review"]
    Config -->|Local| Rules["Deterministic rules"]
    Config -->|Remote| Limit{"Daily allowance"}
    Limit -->|Available| Redact["Minimize identifiers"]
    Limit -->|Exhausted| Rules
    Redact --> Model["OpenAI or Anthropic"]
    Model --> Schema{"Valid structured response"}
    Schema -->|Failure or timeout| Rules
    Schema -->|Valid| Review["Catalog suggestions and missing fields"]
    Rules --> Review
    Manual --> Manager["Manager checks complete order form"]
    Review --> Manager
    Manager --> Service["Order service checks price and availability"]
    Service --> Order["Linked order"]
```

## Operating modes

| AI_PROVIDER | Configuration | Behavior |
|---|---|---|
| local | Default, no key | Local vocabulary, number and date rules, questions and a draft reply |
| disabled | No key | Automatic extraction off, retain the inquiry for manual handling |
| openai | AI_ORG_ID, OPENAI_API_KEY, OPENAI_MODEL | Responses API at the provider's fixed endpoint |
| anthropic | AI_ORG_ID, ANTHROPIC_API_KEY, ANTHROPIC_MODEL | Messages API at the provider's fixed endpoint |

Remote credentials belong to server configuration. Outside the configured organization's UUID the active remote setting resolves to local rules. Demo mode rejects an external AI configuration. Use the organization's LeadPilot switch to gate access to the whole module. Restart the API, bot and worker after changing credentials. Review the [configuration reference](configuration.md) before enabling real traffic.

## Example and review

Try “Нужно три генератора на пять дней с доставкой в пятницу. Бюджет до 50 тысяч рублей”. Inspect the proposed quantity of three, duration of five days and budget of 50,000 RUB. Confirm the calendar date, delivery address and required generator power before preparing the order. The budget is the customer's ceiling. Catalog tariffs, deposits and availability come from OrderFlow.

1. Inspect `GET /api/v1/ai` and the provider shown on the lead. An administrator may run `POST /api/v1/ai/test`. A credential check cannot prove the quality of generated responses.
2. Submit `POST /api/v1/leads` with a message and optional linked customer and manager. Use a UUID Idempotency-Key when retrying the submission.
3. Review the original text, proposed fields, warnings and suggestions. Use `PATCH /api/v1/leads/{id}` while the lead is under review. Clarify missing information with the client.
4. Submit the full operator-approved order payload to `POST /api/v1/leads/{id}/confirm`. Conversion locks the lead and uses a stable order key. Repeated confirmation returns the existing conversion. A Bitrix24 inquiry keeps the external deal link.

## Privacy and limits

The [adapters](../backend/app/modules/leads/providers.py) redact common phone, email, URL, address and name patterns before forwarding a message. Free text can still contain identifiers. Review consent, retention, residency and vendor policy before enabling remote processing. Header suggestions send candidate labels and allowed field names. They do not need customer rows.

Inputs remain untrusted. The model receives no permission to run order actions. Its response must pass schema validation. AI_DAILY_LIMIT defaults to 100 remote operations per organization and local day, shared with header suggestions. AI_TIMEOUT defaults to 15 seconds. The HTTP adapter bounds attempts. Recorded usage includes returned token counts when supplied. Missing configuration, exhausted quota, timeouts and invalid provider responses fall back to local rules with a warning for lead analysis.

The local engine and HTTP contract tests can run without a paid account. Live provider connectivity and spend require separate acceptance in a controlled environment.
