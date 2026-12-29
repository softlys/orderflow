# DataBridge

DataBridge stages customer, equipment or order data for review. Choose one subject per upload. An order row describes one SKU and quantity. For multiple lines use the order editor or API.

```mermaid
flowchart LR
    File["CSV or XLSX"] --> Check{"Resource and format checks"}
    Check -->|Rejected| Fix["Correct source file"]
    Check -->|Accepted| Preview["Select sheet and header"]
    Preview --> Map["Review inferred columns or template"]
    Map --> Validate["Validate in batches"]
    Validate --> Ready["Review errors and duplicates"]
    Ready -->|Validation only| Stop["No business writes"]
    Ready -->|Confirm valid rows| Queue["Transactional outbox"]
    Queue --> Apply["Recheck author and apply batches"]
    Apply --> History["Counts, issues and XLSX report"]
    History --> Fix
```

## Walkthrough

1. Start with [customers_errors.xlsx](../examples/customers_errors.xlsx). Select customers, then inspect the preview. For [multiple_sheets.xlsx](../examples/multiple_sheets.xlsx) choose the intended worksheet and check the header row before proceeding.
2. Review each matched column. Omit irrelevant columns. Save repeated mappings under a named template. The optional suggestion action proposes field names for unmatched labels. Confirm the resulting mapping explicitly.
3. Select a mode and validate. Inspect original values, row numbers, fields and suggested corrections. Download the error workbook. Resolve ambiguous identities before merging any customers.
4. Confirm to process eligible rows. Invalid rows are reported separately. Leave the worker running. Review created, updated, skipped and failed counts before importing corrections. Earlier successful batches can remain committed if later work fails.

| Mode | Existing key | Missing key |
|---|---|---|
| create | Report conflict | Create |
| skip | Count duplicate | Create |
| update | Update eligible match | Report missing target |
| upsert | Update eligible match | Create |
| validate | Report duplicates and validation issues | Validate only |

Validation mode stores the staging report without changing business records. Customers match normalized phone or email, equipment uses SKU, and orders use an import external ID. Distinct external IDs can represent legitimate repeated requests. The [planning rules](../backend/app/modules/imports/planning.py) reject ambiguous contact matches and incompatible changes. Order updates require the same customer and a new or clarification state. The supplied amount, when present, must equal the system quote. A file cannot override pricing by changing its total.

## Interface

All paths below start with `/api/v1/imports`.

| Request | Purpose |
|---|---|
| POST /preview | Multipart file, entity, optional sheet and 1-based header_row |
| GET or POST /templates | List by entity or store a named mapping |
| POST /preview/{id}/suggest | Propose additional header matches |
| POST /preview/{id}/validate | Send mapping and mode. Large jobs return validating |
| POST /{id}/confirm | Queue a ready job with eligible rows |
| GET /{id} | Poll status and counters |
| GET /{id}/errors or /{id}/errors.xlsx | Inspect issues or download the workbook |

The worker validates up to 200 rows per batch and applies up to 40. Checkpoints include the revision, step and offset. Content claims and database constraints prevent another confirmation from reapplying the same staged input. Inspect the job journal before resubmitting a file.

## Input boundaries

- CSV supports UTF-8 with optional BOM, BOM-marked UTF-16 and Windows-1251. Separators include comma, semicolon, tab and vertical bar. Preserve leading zeros by formatting identifiers as text.
- XLSX accepts up to 20 sheets. Convert legacy XLS files to values-only XLSX or CSV first. The parser rejects formulas, macros, external links and embedded objects.
- Limits include a 10 MiB upload, 32 MiB expanded archive, 500 ZIP members, 10,000 data rows, 64 columns, 250,000 cells, 2,048 characters per cell and an 8 MiB text budget. Select headers in the first 30 rows.
- Source rows remain sensitive after parsing. Restrict access to staging tables and error workbooks. Use synthetic data for demonstrations.

See [parser](../backend/app/modules/imports/spreadsheet.py), [batch handling](../backend/app/modules/imports/service.py) and [fixture generator](../examples/generate.py).
