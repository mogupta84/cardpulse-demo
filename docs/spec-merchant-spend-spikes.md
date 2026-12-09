# Spec: merchant spend spikes

**Status:** agreed with Priya, 10 Dec 2026. This spec is the source of truth for the build:
every acceptance criterion has a dbt test (listed in the last column of the criteria table).
Background: [profiling report](profiling-report.md).

## Purpose

Answer the fraud-risk lead's question: "Which merchants had a sudden jump in card spending
this week?" The output is a daily list of merchants whose net card spending this week is far
above their own recent normal, so fraud analysts can check them first.

## Who uses it

- The bank's fraud-risk lead and the fraud analysts, who review the list each morning.
- Built and owned by Priya (data engineering). Production deploys are done by Priya.

## Deadline

Refreshed and ready by **07:00 India time (IST, UTC+5:30) every day**.

The freshness check is a **warning** for now, not an error, because the current extract ends
on 29 Nov 2026 and a strict check would fail every build. Make it an error once the
extract is loaded daily.

## Scope and data rules (decided by Priya, 10 Dec 2026)

- **Currencies:** INR, SGD and AED are all included. The data owner has approved Indian
  data **at merchant level only**: the output has no card or customer columns.
  Staging models are views, so no card-level copy of Indian transactions is stored.
- **Duplicates:** remove duplicate rows, keeping one row per `txn_id`.
- **Missing MCC:** show as `UNKNOWN`; do not fill it from the category.
- **Card numbers in `CARDS.notes`:** Priya raises this with security. This build never
  reads `CARDS`, `CUSTOMERS` or `ACCOUNTS`.

## Definitions

- **Week:** Monday 00:00 to Sunday 23:59, using `txn_ts` as stored (merchant local time).
- **This week:** the latest complete week in the data: the latest Monday-to-Sunday week
  whose Sunday is on or before the date of the latest transaction. Today that is
  23 to 29 Nov 2026.
- **Previous 4 weeks:** the 4 weeks just before this week.
- **Purchase:** a transaction with `txn_type = 'PURCHASE'`, after duplicates are removed.
- **Net spend:** purchase amounts minus refund amounts (`txn_type = 'REFUND'`), in the
  merchant's own currency. Never added across currencies.

## The spike rule

A merchant is flagged when both are true:

1. **Enough history:** at least **20 purchases** in total across the previous 4 weeks.
2. **Jump:** this week's net spend is **at least 3 times** the average weekly net spend of
   the previous 4 weeks. The average is the 4-week net total divided by 4; a week with no
   transactions counts as 0. A merchant whose average is 0 or below is not flagged.

`spike_ratio = this_week_net_spend / prev_4wk_avg_net_spend`. A ratio has no currency, so
merchants in different currencies can be ranked together.

## Output

Models in `ANALYTICS`:

- `stg_transactions` (view): one row per `txn_id`, with `net_amount` (negative for refunds),
  `txn_date` and `week_start`.
- `stg_merchants` (view): one row per merchant, `mcc` never null.
- `merchant_spend_spikes` (table): one row per flagged merchant for this week, sorted by
  `spike_ratio`, highest first.

| Column | Meaning |
|---|---|
| `week_start` | Monday of this week |
| `merchant_id`, `merchant_name`, `category`, `mcc`, `country`, `city` | Merchant details |
| `currency` | The merchant's currency |
| `this_week_net_spend`, `this_week_purchases`, `this_week_refunds` | This week's net spend, purchase count and refund count |
| `prev_4wk_avg_net_spend`, `prev_4wk_purchases` | Previous 4 weeks' average weekly net spend, and total purchase count |
| `spike_ratio` | As defined above, rounded to 2 decimal places |

## Acceptance criteria

| # | Criterion | dbt test |
|---|---|---|
| 1 | One row per `merchant_id` and `week_start`; neither is ever null. | `not_null` on both; `assert_spikes_one_row_per_merchant_week` |
| 2 | Every row has `prev_4wk_purchases >= 20` and `spike_ratio >= 3`. | `assert_spikes_meet_rule` |
| 3 | The output holds exactly the merchants that meet the rule, with the right figures, recomputed independently from `stg_transactions`. | `assert_spikes_match_recomputed` |
| 4 | `spike_ratio` equals `this_week_net_spend / prev_4wk_avg_net_spend`, within 0.01. | `assert_spikes_ratio_consistent` |
| 5 | Duplicates are counted once: `stg_transactions.txn_id` is unique, and the build fails if two raw rows with the same `txn_id` differ. | `unique` and `not_null` on `txn_id`; `assert_raw_duplicates_are_identical` |
| 6 | Spend is net of refunds: `net_amount` is `amount` for purchases and `-amount` for refunds; `txn_type` is only `PURCHASE` or `REFUND`. | `accepted_values` on `txn_type`; `assert_net_amount_signed` |
| 7 | Each row's `currency` matches the merchant's country (INR/IN, SGD/SG, AED/AE). | `accepted_values` on `currency`; `assert_spikes_currency_matches_country` |
| 8 | `mcc` is never null; a missing source value shows as `UNKNOWN`. | `not_null` on `mcc` (both models); `assert_missing_mcc_is_unknown` |
| 9 | `week_start` is a Monday, and is the latest complete week in the data. | `assert_spikes_week_is_latest_complete`; `assert_stg_week_start_is_monday` |
| 10 | Purchase count per day and currency equals `FINANCE_DAILY_CONTROL.purchase_count`, for every date and currency in either table. | `assert_purchase_count_matches_finance` |
| 11 | Net spend per day and currency matches `CARDPULSE_DEV.RAW.FINANCE_DAILY_CONTROL.net_spend` within 0.01%, for every date and currency in either table. | `assert_net_spend_matches_finance` |
| 12 | Freshness: warn if the latest transaction is older than yesterday, India time. Warning only, for now. | `assert_transactions_fresh` (severity `warn`) |
| 13 | The output contains exactly the columns listed above: no card, customer, account or notes columns. | `assert_spikes_columns_allowed` |
| 14 | Every model has a description and at least one test in a `.yml` file next to it. | `assert_models_documented_and_tested` |

Criterion 11 reads `FINANCE_DAILY_CONTROL` from the build's own database: `CARDPULSE_DEV`
for the `dev` target, `CARDPULSE_PROD` in production.

## Open questions

1. A count of distinct cards per merchant would help analysts tell one card's burst from
   many. It is left out until the data owner confirms an aggregate card count is allowed
   for Indian merchants.
