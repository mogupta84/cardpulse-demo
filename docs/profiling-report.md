# Profiling report: CARDPULSE_DEV.RAW

**Request (fraud-risk lead):** "Which merchants had a sudden jump in card spending this week?"

**Profiled:** Thursday 10 December 2026, as `CARDPULSE_AGENT` with `AGENT_ROLE`, against
`CARDPULSE_DEV.RAW` (a zero-copy clone of production). Read-only queries; nothing was built.

**Tables in scope:** `CUSTOMERS`, `CARDS`, `MERCHANTS`, `TRANSACTIONS`. I also used `ACCOUNTS`
(it is the only link from a card to a customer) and `FINANCE_DAILY_CONTROL` (finance's
official daily totals, used to check how amounts should be summed).

Every proposed handling below is a proposal until Priya decides it; decisions made so far
are marked on each problem and listed in section 3. The build follows
[the spec](spec-merchant-spend-spikes.md). Problems 1 and 2 are compliance issues and should be raised first.

## 1. What is in the tables

| Table | Rows visible to me | Key | Notes |
|---|---|---|---|
| `CARDPULSE_DEV.RAW.CUSTOMERS` | 512 (table holds 1,000) | `customer_id`: unique, no nulls | Only AE (257) and SG (255) are visible; Indian customers are hidden by the row access policy, as expected. Email and phone are masked to `***`. Segments: MASS 371, AFFLUENT 111, PRIVATE 30. |
| `CARDPULSE_DEV.RAW.ACCOUNTS` | 1,308 | `account_id`: unique | 637 accounts belong to customers I cannot see. Currencies AED, INR, SGD. 58 accounts are `CLOSED`. |
| `CARDPULSE_DEV.RAW.CARDS` | 1,500 | `card_id`: unique, no nulls | `card_number` is masked to the last 4 digits for all 1,500. 561 cards have a free-text `notes` value. Statuses: ACTIVE 1,347, BLOCKED 85, EXPIRED 68. |
| `CARDPULSE_DEV.RAW.MERCHANTS` | 200 | `merchant_id`: unique, no nulls | IN 112, SG 50, AE 38. 12 categories, each with exactly one MCC (merchant category code, the card-network code for the type of business). |
| `CARDPULSE_DEV.RAW.TRANSACTIONS` | 15,660 | `txn_id`: **not unique** (15,505 distinct) | 26 Oct 2026 06:04 to 29 Nov 2026 22:58: five full Monday-to-Sunday weeks. INR 7,640 rows, SGD 4,078, AED 3,942. PURCHASE 15,338, REFUND 322. Channels: POS, CONTACTLESS, ECOM. |
| `CARDPULSE_DEV.RAW.FINANCE_DAILY_CONTROL` | 105 | `control_date` + `currency` | 35 days × 3 currencies, 26 Oct to 29 Nov 2026. |

### Checks that came back clean

- No nulls in any key, timestamp, amount, currency or auth code column.
- No orphan keys: every transaction has a known card and merchant; every card has a known account.
- No amounts of zero or below. Amounts have at most 2 decimal places.
- No transaction is in the future, before its card was issued, after its card's expiry, or before its account was opened.
- Every transaction's currency matches its card account's currency and its merchant's country (INR with IN, SGD with SG, AED with AE). Each merchant takes only one currency.
- Every merchant has transactions; 198 of 200 are active in all five weeks.
- Customers: no duplicate name plus birth date, no stray spaces, no under-18s, birth dates 1951 to 2005.
- Merchants: no duplicate names, no stray spaces, no missing city or category.
- No near-duplicate transactions (different `txn_id`, same card, merchant, time and amount).

## 2. Data quality problems and proposed handling

### Problem 1 (compliance): full card numbers in `CARDS.notes`

- **What:** 122 of the 1,500 cards have a note that contains what looks like a full, unmasked card number: 110 with 16 digits and 12 with 15 digits (the AMEX length). Formats vary: with spaces, with dashes, or as one run of digits.
- Examples of the wording, with every digit replaced by `#`:
  - "Chargeback raised on ####-####-####-#### for duplicate debit"
  - "Customer read card #### #### #### #### over the phone to confirm a disputed charge"
- The masking policy covers `card_number` only, so these numbers are readable in clear text by my role. This is a PCI DSS (the card industry's data security standard) exposure in production as well as in the dev clone.
- 52 other notes contain a phone number ("Callback requested on +## ##########"). That gets around the phone masking on `CUSTOMERS`.
- I did not print, copy or store any of these values. All counts come from pattern-matching queries that return counts or digit-masked text only.
- **Proposed handling:**
  - Never select `notes` in any model. The merchant spending question does not need it.
  - Report it to the data owner and the security team: the column needs a masking policy, or the source needs cleaning.
  - Priya decides who raises it. I will not change any policy.
- **Decision (Priya, 10 Dec 2026):** Priya raises the card numbers in the notes with security.

### Problem 2 (compliance): Indian cardholders' transactions are visible to me

- **What:** all 7,640 INR transactions (49% of the table) belong to cards whose customers I cannot see. These are the Indian customers.
- The row access policy hides those customers in `CUSTOMERS`. `ACCOUNTS`, `CARDS` and `TRANSACTIONS` have no matching policy, so I can read the Indian cardholders' accounts, cards and every transaction.
- The rule is that Indian customer data must stay in India. A transaction tied to a card ID is customer data even without a name.
- **Proposed handling:** Priya to decide before anything is built. Options:
  - (a) Build the merchant report on AED and SGD only, keeping only cards whose customer is visible to me. An in-region role builds the INR part.
  - (b) Confirm with the data owner that merchant-level totals, with no card or customer detail, may leave India, and include INR in the totals only.
  - Either way, raise the missing row access policy on `ACCOUNTS`, `CARDS` and `TRANSACTIONS` with the governance owner.
- **Decision (Priya, 10 Dec 2026):** option (b). Include INR at merchant level only; the data owner has approved merchant totals with no card or customer columns.

### Problem 3: duplicate transaction rows

- **What:** 155 `txn_id` values appear exactly twice. In every case the two rows are identical in every column, so they are load duplicates, not two real payments. 4 of them are refunds.
- Finance agrees: `FINANCE_DAILY_CONTROL` matches our figures on all 105 days only after duplicates are removed. With duplicates left in, only 6 of 105 days match.
- **Proposed handling:**
  - Remove duplicates in `stg_transactions`, keeping one row per `txn_id`.
  - Add a `unique` test on `txn_id` in staging.
  - Add a test or monitor on the raw duplicate count, so a change in the rate gets noticed.
  - If two rows with the same `txn_id` ever differ, fail the build rather than pick one.
- **Decision (Priya, 10 Dec 2026):** remove duplicates on `txn_id`, keeping one row per `txn_id`.

### Problem 4: refunds are stored as positive amounts

- **What:** 322 rows (318 after removing duplicates) have `txn_type = 'REFUND'` with a positive `amount`. Adding up `amount` directly counts refunds as spending.
- Finance's net spend is purchases minus refunds. That matches on all 105 days, and finance's purchase count matches too.
- 280 of the 318 refunds have an earlier purchase on the same card at the same merchant. The other 38 probably refund purchases from before 26 Oct, outside the extract.
- Refunds jumped in the latest week: 97, against 40 to 70 in each of the four earlier weeks. Two INR merchants account for 42 of them: `M00159` had 22 refunds (0 or 1 in earlier weeks) and `M00134` had 20 (at most 1 earlier). That may itself interest the fraud-risk lead.
- **Proposed handling:**
  - In staging, add a signed amount: negative for refunds.
  - Priya and the fraud-risk lead decide what "card spending" means. My suggestion: measure purchases only (gross spend) for the jump, and show refunds beside it. Net spend would let a burst of refunds hide part of a spike.
  - Add an `accepted_values` test: `txn_type` is only `PURCHASE` or `REFUND`.
- **Decision (Priya, 10 Dec 2026):** spend is net of refunds.

### Problem 5: data stops on 29 November; there is no "this week"

- **What:** the latest transaction is 29 Nov 2026 22:58. Today is Thursday 10 Dec 2026.
  - The current week (Mon 7 to Sun 13 Dec) has no data.
  - Last week (30 Nov to 6 Dec) has no data either.
  - The finance control table also ends on 29 Nov.
- **Proposed handling:**
  - Ask Priya and the fraud-risk lead what "this week" means. My suggestion: the latest complete Monday-to-Sunday week in the data, now 23 to 29 Nov 2026, with the week's dates printed on the report.
  - Add a freshness test on `txn_ts`, so a stale load is visible instead of silently reporting an old week.
  - Separately, ask the source owner why the extract is 11 days behind.
- **Decision (Priya, 10 Dec 2026):** "this week" is the latest complete week in the data. Ready by 07:00 India time. The freshness check is a warning for now, since this extract ends on 29 November.

### Problem 6: transactions on closed accounts

- **What:** 58 cards are `ACTIVE` but sit on an account whose status is `CLOSED`. Those 58 cards made 665 transactions (INR 304, SGD 224, AED 137), spread across all five weeks.
- `ACCOUNTS` has no closing date, so I cannot tell whether the transactions came before or after the account closed.
- **Proposed handling:**
  - Keep these transactions in the spending totals; they are real card payments.
  - Report the mismatch to the source owner, and ask for a closing date.
  - Add a warning-level test (one that reports but does not fail the build) for active cards on closed accounts.
  - It may also be a fraud signal worth showing the fraud-risk lead.

### Problem 7: cards issued before their account was opened

- **What:** 448 of the 1,500 cards have an `issued_at` date earlier than their account's `opened_at`. The median gap is about 610 days and the largest is 1,902 days. 212 of these cards belong to customers I cannot see.
- This is impossible in practice, so one of the two dates is wrong. Possibly `opened_at` was reset by an account migration.
- **Proposed handling:**
  - It does not affect the merchant spending question, which uses neither date. Do not fix it in staging.
  - Report it to the source owner.
  - Add a warning-level test so it stays visible.

### Problem 8: timestamps have no time zone

- **What:** `txn_ts` is `TIMESTAMP_NTZ` (a timestamp with no time zone) across three countries: India +5:30, UAE +4, Singapore +8. All transactions fall between 06:00 and 22:59, which suggests local time.
- Finance's daily totals match when grouped on the date of `txn_ts` as stored.
- **Proposed handling:** treat `txn_ts` as the merchant's local time, and build weeks from it as stored. This keeps us consistent with finance. Ask the source owner to confirm.

### Problem 9: amounts are in three currencies

- **What:** INR, SGD and AED. Typical purchase sizes differ by about 40 times: median INR 2,431, AED 163, SGD 66.
- This is expected, not an error, but it shapes the design.
- **Proposed handling:** never add across currencies. Measure each merchant's jump in the merchant's own currency, as a ratio to its own earlier weeks. A ratio has no currency, so merchants can be ranked side by side. Each merchant uses only one currency, so there is no mixing within a merchant.

### Problem 10: 11 merchants have no MCC

- **What:** 11 of the 200 merchants have a null `mcc`. All 11 have a `category`, and every category maps to exactly one MCC.
- **Proposed handling:** keep these merchants; they still have transactions. Two options for Priya:
  - (a) Fill the MCC from the category in staging.
  - (b) Leave it as an explicit `UNKNOWN` and use `category` for display.
  - Either way, add a `not_null` test on `category`.
- **Decision (Priya, 10 Dec 2026):** show a missing `mcc` as `UNKNOWN` in staging. Do not fill it from the category. `mcc` then gets a `not_null` test, and the 11 merchants stay in the data.

### Problem 11: small merchants make "sudden jump" noisy

- **What:** a typical merchant has 13 purchases a week. The quietest 10% of merchant-weeks have 5 or fewer, and one merchant-week has a single purchase. Two merchants were active in only 4 of the 5 weeks.
- A move from 2 purchases to 6 would read as a 200% jump.
- Only 4 earlier weeks exist to compare against.
- **Proposed handling:** a design question for the spec, not a data fix. Suggest a minimum baseline before a merchant can be flagged: for example, purchases in at least 3 of the 4 earlier weeks, plus a minimum weekly purchase count. Show the number of purchases and distinct cards beside each ratio. Agree the thresholds with the fraud-risk lead.
- **Decision (Priya, 10 Dec 2026):** at least 20 purchases across the previous 4 weeks, and this week's net spend at least 3 times their weekly average. See the spec.

## 3. Decisions

### Made (Priya, 10 Dec 2026)

| Problem | Decision |
|---|---|
| 3. Duplicate transaction rows | Remove duplicates on `txn_id`, keeping one row per `txn_id`. |
| 10. Merchants with no MCC | Show a missing `mcc` as `UNKNOWN`. Do not fill it from the category. |
| 1. Card numbers in `CARDS.notes` | Priya raises the card numbers with security. The build never reads `CARDS.notes`. |
| 2. Indian cardholders' transactions | Include INR at merchant level only. The data owner has approved merchant totals with no card or customer columns. |
| 4. Refunds | Spend is net of refunds: purchases minus refunds. |
| 5. No data for "this week" | "This week" is the latest complete week in the data (now 23 to 29 Nov 2026). Ready by 07:00 India time. The freshness check is a warning for now, because the extract ends on 29 Nov. |
| 11. Small merchants | A merchant needs at least 20 purchases in the previous 4 weeks before it can be flagged; flagged when this week's net spend is at least 3 times the previous 4 weeks' average. |

### Still open

1. Who raises the phone numbers in `CARDS.notes`, and the missing row access policy on `ACCOUNTS`, `CARDS` and `TRANSACTIONS` (problems 1 and 2).
2. Keep transactions on closed accounts, and report the mismatch (problem 6).
3. Leave the card and account date mismatch alone, and report it (problem 7).
4. Treat `txn_ts` as merchant local time (problem 8). The spec uses this for now.
