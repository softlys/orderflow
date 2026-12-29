# Order lifecycle

An order is a customer's request, its commercial terms and its current operational state. A reservation tracks the physical units for one order line. Payments and preparation tasks each have their own state. The API returns the actions the current member can take in `transitions`. Refresh this list after every write.

## Allowed paths

The graph follows [TRANSITIONS](../backend/app/modules/orders/policy.py). Each arrow is a possible state change before applying role, timing and inventory checks. Use the assignment command for the arrow from `confirmed` to `assigned`.

```mermaid
stateDiagram-v2
    [*] --> new
    new --> clarification
    new --> confirmed
    new --> cancelled
    clarification --> new
    clarification --> confirmed
    clarification --> cancelled
    confirmed --> assigned
    confirmed --> cancelled
    assigned --> preparing
    assigned --> cancelled
    preparing --> ready
    preparing --> cancelled
    ready --> delivering
    ready --> issued
    ready --> cancelled
    delivering --> issued
    delivering --> ready
    issued --> awaiting_return
    issued --> returned
    awaiting_return --> returned
    returned --> completed
    completed --> [*]
    cancelled --> [*]
```

`overdue` is a calculated flag. An open order becomes overdue when its deadline passes. Unless the creator provides one, the deadline is 18:00 in the organization's time zone on the pickup date. The due date for returning equipment is a separate field, `end_date`.

## From request to reservation

The following paths are relative to `/api/v1`. The [HTTP handlers](../backend/app/modules/orders/api.py) and [shared commands](../backend/app/modules/orders/service.py) also serve as references for other clients.

1. Call `POST /orders/quote` with a customer, dates and equipment quantities. The response includes available quantities and prices. A quote never holds stock.
2. Send `POST /orders` with an `Idempotency-Key`. The service validates the customer, checks availability, snapshots the lines and allocates an organization-local number such as `ORD-2026-000001`. The order starts in `new`. Reuse the same key and body only when retrying that submission.
3. Edit the request with `PUT /orders/{id}` while it is `new` or `clarification`. A customer change is restricted once money is held or a CRM deal is linked. A lower total or deposit cannot put the existing balance above its limit.
4. If `possible_duplicate_id` is set, compare the two requests. Cancel an accidental duplicate with a reason. For two genuine orders, acknowledge the match with `POST /orders/{id}/review`. This clears the warning and records the review.
5. Send `POST /orders/{id}/transition` with `status` set to `confirmed` and the current `version`. The service locks equipment in UUID order and rechecks every line. Success creates reservations and inventory movements. A conflict rolls back the transaction. Two drafts can therefore request the last unit, while only one can reserve it for overlapping dates.

## Assignment and preparation

With automatic assignment enabled, confirmation immediately tries to find an on-shift worker. Otherwise a manager can call `POST /orders/{id}/assign` with `version`. Omit `assignee_id` to run [the ranking algorithm](business-rules.md#assignment), or supply an active staff membership for manual assignment. A lack of candidates leaves the order in its current state and records the reason in the audit log.

A successful assignment moves the order to `assigned` and creates a preparation task. Reassignment is available while `assigned`. It cancels the previous assignee's open generated preparation task and creates one for the new assignee. Repeating the same assignment has no effect.

Move the order through `preparing` and `ready`. For pickup, issue directly from `ready`. For delivery, move through `delivering`. A failed delivery can return to `ready`. Task completion and order readiness are separate commands.

## Issue, extend and return

| Operation | Conditions and effects |
|---|---|
| Transition to `issued` | All lines must still be reserved. The service checks capacity from the earlier of pickup and today through the later of the due date and tomorrow, excluding this order. It also checks outstanding physical loans. It records issue time and can move a reservation's start earlier. |
| `POST /rentals/{id}/extend` | Supply `version` and a later `end_date` within the organization's maximum rental period. Allowed from confirmation through `awaiting_return` before any partial return. The service rechecks the full interval and reprices from saved rates. Discount, delivery fee and operational deadline stay unchanged. |
| Transition to `awaiting_return` | Optional operational step after issue. Units remain checked out. |
| `POST /rentals/{id}/return` | Send `version` and one entry per returned equipment ID with `quantity` and optional `damaged` count. Quantities must fit the remaining loan. Damaged units must fit the returned quantity. A partial return reduces the outstanding units and leaves the order open. |
| Transition to `returned` | Records all outstanding units as returned. Use the itemized return for damage. Only the last outstanding return moves the order into this state. |
| Transition to `completed` | Requires `returned` and zero held deposit. Records `completed_at`. Settlement of outstanding rent remains an accounting responsibility. |

A damaged return increases the equipment's damaged count and alerts managers to check future bookings. Those bookings stay in place until a manager resolves the shortage. The [rental service](../backend/app/modules/orders/rentals.py) writes movement records for each affected line.

## Cancellation and retries

Provide a nonblank reason when transitioning to `cancelled`. Cancellation releases reserved quantities and cancels open linked tasks. A delivery in progress must first return to `ready`. After issue, use the physical return process. Record any refund and deposit return explicitly in the [payment ledger](business-rules.md#payments-and-deposits). See [permissions](permissions.md) for the shorter customer cancellation window.

Versioned writes lock the order before comparing `version`. A stale version produces HTTP 409. Reload the order and inspect its history before choosing a new action. Confirming with automatic assignment can advance the version more than once. Extensions, partial returns and reassignment can repeat a state in the history. Use the version returned by the server.

### Example

A manager confirms an order for three tripods, assigns an employee and issues all three after preparation. Two return early, including one damaged unit. The active loan now holds one unit and damaged stock grows by one. The manager returns the last tripod, records the deposit return and completes the order. The original line still shows three units and the agreed price. Inventory movements explain where those units went.
