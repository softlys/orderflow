# Access matrix

One user may have several memberships. The selected session identifies one organization and one membership. An inactive account or inactive membership cannot act. `X-Org-ID` detects a stale browser tab. It cannot grant membership. A manager can work across records of the selected organization, including customers assigned to another manager.

| Operation | Owner | Administrator | Manager | Employee | Warehouse | Courier | Customer |
|---|---|---|---|---|---|---|---|
| Profile, sessions, alerts and preferences | Own | Own | Own | Own | Own | Own | Own |
| View orders | All | All | All | Assigned | Assigned | Assigned | Own |
| Create order and request quote | Yes | Yes | Yes | — | — | — | Own |
| Edit draft, review duplicate, assign or extend | Yes | Yes | Yes | — | — | — | — |
| Cancel eligible orders | Yes | Yes | Yes | — | — | — | Limited |
| Prepare and process returns | Yes | Yes | Yes | Assigned | Assigned | — | — |
| Delivery and handover | Yes | Yes | Yes | Handover | Handover | Assigned | — |
| Edit catalog and service damaged stock | Yes | Yes | Yes | — | Yes | — | — |
| Read equipment | Yes | Yes | Yes | Yes | Yes | Yes | Public fields |
| Customer records, merge and archive | Yes | Yes | Yes | — | — | — | — |
| Read and advance tasks | All | All | All | Assigned | Assigned | Assigned | — |
| Create, edit, approve and reopen tasks | Yes | Yes | Yes | — | — | — | — |
| Team list, schedules and statistics | Yes | Yes | Yes | Self | Self | Self | — |
| Payments, reports and business exports | Yes | Yes | Yes | — | — | — | — |
| DataBridge, LeadPilot, CRM operations | Yes | Yes | Yes | — | — | — | — |
| Invite, block and change roles | Yes | Limited | — | — | — | — | — |
| Audit log, organization and connection settings | Yes | Yes | — | — | — | — | — |

**Assigned** means the current membership is the record's assignee. Access to a task alone does not grant access to the associated order. **Own** for orders means the membership's linked customer. Customers may cancel new requests and requests under clarification. Confirmed orders can be cancelled by their customer only before the start day. Customer requests cannot set a manager, discount, external ID or elevated priority. The service derives delivery charges.

Employees and warehouse members can prepare, mark ready, issue and receive their assigned equipment. Couriers can start delivery and then issue an assigned order. The server filters actions by the [current phase](order-lifecycle.md). Assigned workers may check existing items but cannot rewrite their text. Review, rework and approval are management actions.

Comments and attachments inherit access from their subject. Internal comments are hidden from customers. Treat files uploaded to a customer-visible order as shared. Store staff-only material on a restricted task. The audit timeline requires a management role and the organization-wide audit log requires administrator or owner.

Only the owner can invite an administrator. An administrator cannot change another administrator or the owner. The staff editor cannot transfer ownership, promote a customer, block the owner or block the current account. A role change or block revokes sessions for that membership.

Feature switches gate the corresponding module permissions. Telegram self-registration creates a customer. Employee linking requires an expiring invitation. Sessions and bot callbacks re-resolve permissions server-side. See [grants](../backend/app/core/access.py), [order policy](../backend/app/modules/orders/policy.py) and [team checks](../backend/app/modules/employees/service.py).
