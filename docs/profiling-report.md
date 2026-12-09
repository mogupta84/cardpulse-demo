# Profiling report: CARDPULSE_DEV.RAW

Request: the fraud-risk lead asked "Which merchants had a sudden jump in card
spending this week?"

Profiled on 9 Dec 2026 as `CARDPULSE_AGENT` / `AGENT_ROLE`, against the
zero-copy clone `CARDPULSE_DEV.RAW`. All counts below are what this role can
see. No card numbers, emails or phone numbers were read or printed.

## Summary

The data is mostly clean and complete, and it is good enough to answer the
question once five problems are handled. The two that matter most:

1. **155 transactions are loaded twice.** After removing them, our daily totals
   match finance's official figures exactly, for all 105 day and currency pairs.
2. **The card notes field holds what look like full card numbers** for 122
   cards. This is a PCI DSS issue, separate from this request, and needs
   escalating.

Three decisions need Priya before we design: what "this week" means (the data
ends on 29 Nov), how to treat refunds, and how to handle Indian (INR)
transactions given the data residency rule.

## Decisions

Recorded on 9 Dec 2026.

| # | Problem | Decision |
|---|---|---|
| 1 | Duplicate transactions | Remove duplicates on `TXN_ID`: keep one row per `TXN_ID` in `stg_transactions`, with a `unique` test on `TXN_ID`. |
| 6 | Merchants with no MCC (merchant category code) | Show a missing MCC as `UNKNOWN` in `stg_merchants`, with a `not_null` test on the cleaned column. |

Still open: 2 (card numbers in notes), 3 (Indian transactions), 4 (what
"this week" means) and 5 (refunds). The rest of item 6 has no decision yet.

## What the tables hold

| Table | Rows visible | Key | Notes |
|---|---|---|---|
| `CARDPULSE_DEV.RAW.TRANSACTIONS` | 15,660 | `TXN_ID` | 26 Oct to 29 Nov 2026 (5 full Monday weeks). 3 currencies: AED, INR, SGD. Types PURCHASE (15,338) and REFUND (322). |
| `CARDPULSE_DEV.RAW.CARDS` | 1,500 | `CARD_ID` | 6 brands. 1,347 ACTIVE, 85 BLOCKED, 68 EXPIRED. |
| `CARDPULSE_DEV.RAW.CUSTOMERS` | 512 of 1,000 | `CUSTOMER_ID` | Only AE and SG customers visible. Indian customers are hidden from this role by design. |
| `CARDPULSE_DEV.RAW.MERCHANTS` | 200 | `MERCHANT_ID` | 12 categories, 3 countries (AE, IN, SG), 10 cities. |

Checks that passed, with no problems found:

- No nulls in any transaction column. No zero or negative amounts. No
  timestamps in the future, none at exactly midnight.
- Every transaction links to a card and a merchant. Every card links to an
  account.
- Transaction currency always matches the card account's currency and the
  merchant's country (AED with AE, INR with IN, SGD with SG).
- No transactions on blocked or expired cards, and none before a card was
  issued.
- Card numbers are all masked to the last 4 digits for this role.
- Merchant IDs and names are unique. Every MCC (merchant category code) that
  is present is 4 digits, and each category maps to one MCC.
- Customer IDs are unique. No missing names or birth dates, nobody under 18,
  no likely duplicate people (same name and birth date).
- Daily volume is steady: about 420 to 515 transactions a day, no missing days.

## Data quality problems and proposed handling

Each item needs Priya's decision before it is built in. The proposal is what I
would do by default.

### 1. Duplicate transactions (high impact)

- **What:** 155 `TXN_ID`s appear twice, 310 rows in all. Both copies are
  identical in every column. They are spread evenly across the 5 weeks
  (56 to 68 duplicate rows a week).
- **Evidence they are load errors, not real repeat purchases:** with duplicates
  removed, net spend and purchase count match
  `CARDPULSE_DEV.RAW.FINANCE_DAILY_CONTROL` exactly on all 105 day and
  currency pairs. With duplicates kept, only 22 of 105 match.
- **Effect on the question:** a duplicate inflates a merchant's spend for that
  week and could create a false "jump".
- **Decided:** remove duplicates on `TXN_ID`.
- **Proposal:** keep one row per `TXN_ID` in `stg_transactions`. Add a
  `unique` test on `TXN_ID`, and a test that daily net spend per currency
  matches the finance control table. Ask the source team why the extract
  repeats rows.

### 2. Full card numbers in the card notes field (PCI DSS, escalate)

- **What:** `CARDPULSE_DEV.RAW.CARDS.NOTES` is free text and is not masked.
  561 cards have a note. In 122 of them, once spaces and dashes are removed,
  there is a run of 15 or 16 digits starting with 2 to 6, which is the shape of
  a card number. For 12 of those, the last 4 digits match the card's own
  masked number. I counted these with a query and did not read or print any
  of the values.
- **Effect on the question:** none; we do not need the notes column.
- **Proposal:** never select `NOTES` into any model; build `stg_cards` with an
  explicit column list that leaves it out. Escalate to Priya and the data owner
  so the source can be cleaned and a masking policy added to `NOTES`. Changing
  masking policies is outside what I am allowed to do.

### 3. Indian (INR) transactions and the data residency rule

- **What:** 7,640 transactions (49%) are in INR at Indian merchants. Their
  cards belong to accounts whose customers this role cannot see. 637 of 1,308
  accounts and 740 of 1,500 cards have no visible customer for the same reason.
  The transactions themselves are not hidden.
- **Effect on the question:** a merchant-level spend analysis does not need
  customer details, so INR merchants can be included without touching hidden
  data. But the output would carry Indian card spend into a shared model.
- **Proposal:** ask Priya whether INR transactions may appear in this model at
  merchant level, or must be filtered out or built in-region. Until answered,
  do not join to customers at all, so the hidden rows never matter.

### 4. "This week" is not in the data

- **What:** today is Wed 9 Dec 2026, but the latest transaction is Sun 29 Nov.
  The weeks of 30 Nov and 7 Dec are missing. The finance control table also
  stops on 29 Nov, so the whole load is behind, not just transactions.
- **Effect on the question:** a model that uses the calendar week would show
  nothing for "this week".
- **Proposal:** define "this week" as the latest complete Monday-to-Sunday
  week in the data (currently 23 to 29 Nov), and show that date range in the
  output. Add a freshness test that warns when the newest transaction is more
  than 2 days old. Ask the source team why loads stopped after 29 Nov.

### 5. Refunds are stored as positive amounts

- **What:** all 322 refunds have a positive `AMOUNT`; the sign is only in
  `TXN_TYPE`. Refunds also do not link back to their purchase: none share an
  auth code with a purchase on the same card. Refunds nearly doubled in the
  latest week (97, against 41 to 73 before).
- **Effect on the question:** summing `AMOUNT` without looking at the type
  would count refunds as extra spend.
- **Proposal:** measure gross purchase spend (purchases only) for the jump,
  and report refunds as a separate column. Finance's net spend subtracts
  refunds, and we can match that if Priya prefers net. Add an
  `accepted_values` test on `TXN_TYPE`.

### 6. Smaller issues

| Problem | Count | Proposal |
|---|---|---|
| Merchants with no MCC | 11 of 200 | **Decided:** keep them and show the MCC as `UNKNOWN`. Category is always filled, so grouping by category still works. |
| Cards with status EXPIRED but an expiry date in the future (Jan 2027 to Dec 2031) | 68 | Trust `STATUS` as the source's word; no effect on this question since no transactions are on those cards. Report to the source team. |
| Auth codes shared by different transactions | 138 codes | Likely random collisions of short codes; do not use `AUTH_CODE` as a key. |
| Customer data is only partly visible | 512 of 1,000 | Expected (residency rule). Do not build customer-level checks that assume all rows are visible. |

## Notes for the design

- Amounts must be compared per currency, never added across AED, INR and SGD.
  A "jump" should be a ratio against the merchant's own baseline, which works
  the same in any currency.
- There are only 4 earlier weeks to use as a baseline. A merchant with very
  few transactions can show a large ratio from a handful of purchases, so the
  design should set a minimum volume.
- A first look, after removing duplicates and using purchases only, shows a
  few merchants whose week of 23 Nov spend was 4 to 7 times their average of
  the 4 earlier weeks. This is only a sanity check, not the answer; the
  definition of "jump" still needs agreeing with the fraud-risk lead.
