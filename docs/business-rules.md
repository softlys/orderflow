# Pricing, dispatch and reporting

## Rental terms

Dates denote local calendar days. Pickup is inclusive and the agreed return date is exclusive. A rental from 5 to 8 January costs three days. An order requires distinct equipment lines and positive quantities. For each line let `d` be the day count, `D` the daily tariff, `W` the weekly tariff and `q` the quantity.

- Unit rental charge = `floor(d / 7) × min(7D, W) + min((d mod 7) × D, W)`.
- Line charge = `q × unit rental charge`. Subtotal is the sum of line charges.
- Order total = `subtotal − fixed discount + delivery fee`. Discount must be between zero and subtotal.
- Deposit requested = sum of `q × deposit per unit`. The deposit is separate from the rental charge.
- Payment balance = payments minus refunds. Held deposit = deposits minus deposit returns. Voided entries are skipped. The ledger replay must stay within both requested amounts at every step.

With a daily rate of 100 and weekly cap of 550, six days cost 550, seven also cost 550 and eight cost 650. Two units for eight days, a discount of 100 and delivery of 250 produce a total of 1,450. A deposit of 300 per unit adds 600 to the separate deposit requirement. [Pricing](../backend/app/modules/orders/pricing.py) uses Decimal with half-up rounding to two places. Extensions use the stored rates. Partial returns release stock and keep the agreed rental price.

## Capacity and assignment

For each requested interval, free stock is serviceable quantity less the peak concurrent sum of outstanding reserved and issued units, floored at zero. A late issued unit stays unavailable until returned. Confirmation rechecks capacity under equipment locks. Handover also checks physical stock. See the [order lifecycle](order-lifecycle.md).

Automated assignment considers active, available employee, warehouse and courier memberships on shift in the organization's time zone. Shift start is inclusive and end is exclusive. The highest score wins, with membership UUID order breaking ties.

`score = 10 × category match + 5 × role fit − open tasks × priority weight`

A match or fit contributes one before multiplication. A courier fits delivery and warehouse staff fit pickup. Weights are 2, 4, 7 and 12 for low, normal, high and urgent priority. Completed and cancelled tasks are excluded. If no one qualifies, the order stays unassigned. Managers can override the selection. [Assignment logic](../backend/app/modules/orders/assignment.py) records the rationale.

## Management report

The [analytics service](../backend/app/modules/analytics/service.py) defaults to 30 local calendar days including today. Both report boundaries are inclusive. The previous window has the same length and ends the day before the selected start. Dates convert to UTC for database comparison. The maximum period is 731 days. Ratios display zero for an empty denominator.

| Measure | Formula and population |
|---|---|
| Orders and daily order volume | Count orders created in the period, grouped by local creation day for the series |
| New, completed, cancelled | Count the current status of that creation cohort |
| Active and overdue | Active excludes completed and cancelled. Overdue means active with a deadline before now. Overdue percentage divides by all orders created in the period |
| Order value and average | Sum non-cancelled totals. Divide by the non-cancelled count for average ticket |
| Confirmed value | Exclude cancelled, new and clarification statuses |
| Revenue and deposit flow | Sum non-voided payments less refunds and separately deposits less returns by posting day, including postings to older orders |
| Processing hours | Mean elapsed hours from creation to completion for completed records in the cohort |
| New and repeat customers | Count unmerged registrations in the period. Repeat customers have a non-cancelled order in the cohort and at least two by period end |
| Conversion | Leads created in the period with a linked order divided by all selected leads. Order-dependent filters restrict this population to linked records |
| Staff and workload | Count assigned tasks created in the window by member. Active excludes done and cancelled. Rework sums recorded returns for revision |
| On-time completion | Completed tasks with a deadline met divided by completed tasks with a deadline, by task creation cohort |
| Sources and status groups | Count selected orders by source and current status |
| Popularity | Sum non-cancelled order line quantities by equipment and category |
| Utilization | Non-cancelled reserved unit-days overlapping the window divided by current catalog quantity times window days. Early returns cap the interval after the local return day, with at least one rental day |

Utilization is a reservation estimate. It uses today's stock denominator and does not reconstruct historical capacity changes or individual partial-return timestamps. Revenue measures cash movement. It is not tax or accrual accounting. Current statuses can change reports for earlier cohorts.
