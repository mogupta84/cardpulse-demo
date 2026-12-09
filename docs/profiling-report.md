# Profiling report: CardPulse raw data

Request: "Which merchants had a sudden jump in card spending this week?" (fraud-risk team)
Profiled: `CARDPULSE_DEV.RAW`, as `AGENT_ROLE`.

## What I looked at

| Table | Rows I can see | Notes |
|---|---|---|
| customers | 512 | Only AE (257) and SG (255). No Indian customers are visible to my role. |
| accounts | 1,308 | Currencies INR, AED, SGD |
| cards | 1,500 | 1,347 active, 85 blocked, 68 expired. `card_number` is masked to the last 4 digits. |
| merchants | 200 | IN 112, SG 50, AE 38 |
| transactions | 15,660 | 26 Oct 2026 to 29 Nov 2026 (5 full weeks, Monday to Sunday) |
| finance_daily_control | 105 | One row per day per currency (35 days x 3 currencies) |

Transactions by type: PURCHASE 15,338, REFUND 322.
Amounts: all positive, from 12.77 to 15,971.80, in the transaction's own currency (INR 7,640 rows, SGD 4,078, AED 3,942).

## Data quality problems

| # | Problem | Size | Proposed handling | Priya's decision |
|---|---|---|---|---|
| 1 | Duplicate transactions: the same `txn_id` appears twice | 155 ids, 155 extra rows (1%) | Keep one row per `txn_id` | Agreed: deduplicate on `txn_id` |
| 2 | Merchants with no merchant category code (`mcc`) | 11 of 200 | Show as `UNKNOWN`, keep the merchant | Agreed: `UNKNOWN` |
| 3 | Full card numbers written in `cards.notes` free text | 122 cards | Out of scope for this request. Raise with the data owner: this is a PCI DSS exposure in production. | Raise separately with the card data owner |
| 4 | Refunds are stored as positive amounts; only `txn_type = 'REFUND'` marks them | 322 refunds | Subtract refunds from spend, so a merchant refunding cancelled bookings does not look like a spending spike | Agreed: subtract refunds |

No transactions point to an unknown merchant or card.

## Not visible to me

- Indian customers (row access policy): totals by customer country would be incomplete if run under my role.
  This request is by merchant, so it is not affected.
- Customer email and phone (masked).
