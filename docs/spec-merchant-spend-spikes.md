# Spec: merchant spend spikes

Status: draft, 9 Dec 2026. Built from the findings in
`docs/profiling-report.md`.

## Purpose

Answer the fraud-risk lead's question: "Which merchants had a sudden jump in
card spending this week?" The output is a daily list of merchants whose card
spend this week is far above their own recent normal, so the fraud-risk team
can review them first.

## Who uses it

- **Primary:** the bank's fraud-risk lead and their analysts, who review the
  list each morning.
- **Owner:** Priya (data engineering), who deploys and runs it.

## Deadline

The output must be refreshed and ready by **07:00 every day**.

## Definitions

- **Week:** Monday to Sunday.
- **This week:** the latest Monday-to-Sunday week that has data. During a
  week, this is the week so far (Monday up to the latest loaded day).
  *Open question 1 below.*
- **Previous 4 weeks:** the 4 complete weeks immediately before this week.
- **Spend:** the sum of `AMOUNT` for PURCHASE transactions, in the
  transaction's own currency. Refunds are excluded. *Open question 2 below.*
- **Purchases:** the count of PURCHASE transactions.
- **Transactions are counted once:** duplicates are removed on `TXN_ID`
  (decided).

## The spike rule

A merchant is flagged when **both** are true:

1. **This week's spend is at least 3 times the average weekly spend of the
   previous 4 weeks.** The average is the 4-week total divided by 4, so a week
   with no spend counts as 0.
2. **The merchant had at least 20 purchases in the previous 4 weeks.** This
   stops merchants with very little history from being flagged on a handful
   of purchases.

Amounts are never added across currencies. Each merchant is compared only to
its own history, in its own currency. In the data today, every merchant
trades in exactly one currency.

## Output

One model, `CARDPULSE_DEV.ANALYTICS.merchant_spend_spikes` in development,
built to `CARDPULSE_PROD.ANALYTICS` by Priya's production deploy.

One row per flagged merchant for this week, with these columns:

| Column | Meaning |
|---|---|
| `week_start` | Monday of this week |
| `data_through` | latest transaction date included |
| `merchant_id`, `merchant_name` | the merchant |
| `category`, `mcc` | merchant category; MCC shows `UNKNOWN` when missing (decided) |
| `country`, `city` | where the merchant is |
| `currency` | currency of all amounts in the row |
| `this_week_spend` | spend this week |
| `this_week_purchases` | purchases this week |
| `prev_4wk_avg_spend` | average weekly spend over the previous 4 weeks |
| `prev_4wk_purchases` | purchases over the previous 4 weeks |
| `spend_ratio` | `this_week_spend / prev_4wk_avg_spend`, 2 decimals |
| `this_week_refunds` | refund amount this week, for context only |

Sorted by `spend_ratio`, highest first. The output holds no card numbers and
no customer data.

## Acceptance criteria

Each becomes a dbt test.

1. `TXN_ID` is unique in `stg_transactions`.
2. Daily purchase count per currency in `stg_transactions` matches
   `CARDPULSE_DEV.RAW.FINANCE_DAILY_CONTROL` exactly.
3. Every output row has `this_week_spend >= 3 * prev_4wk_avg_spend`.
4. Every output row has `prev_4wk_purchases >= 20`.
5. No merchant that meets both rules is missing from the output.
6. `merchant_id` is unique in the output, and not null.
7. `currency` is one of AED, INR, SGD, and is not null.
8. `mcc` is never null in `stg_merchants`; missing values read `UNKNOWN`.
9. `week_start` is a Monday.
10. Freshness: the latest transaction is no more than 2 days old. Warn if
    older (the current load stops on 29 Nov).
11. No model selects `CARDS.NOTES` or any customer column.
12. **Known-answer check** on the current development data (this week = 23 to
    29 Nov 2026): exactly 5 merchants are flagged, M00167, M00198, M00179,
    M00120 and M00195. M00119 must not be flagged: its spend ratio is 5.30,
    but it had only 9 purchases in the previous 4 weeks.
13. Net spend (purchases minus refunds) per day and currency in
    `stg_transactions` matches `net_spend` in
    `CARDPULSE_DEV.RAW.FINANCE_DAILY_CONTROL` within 0.01%. Every day and
    currency in the control table must be present in our data, and the
    other way round.

### How each criterion is tested

| # | dbt test |
|---|---|
| 1 | `unique` on `stg_transactions.txn_id` |
| 2 | `tests/assert_purchase_count_matches_finance_control.sql` |
| 3 | `expression_is_true` on `merchant_spend_spikes` |
| 4 | `expression_is_true` on `merchant_spend_spikes` |
| 5 | `tests/assert_no_qualifying_merchant_missing.sql` (recomputes the rule a second way) |
| 6 | `unique` and `not_null` on `merchant_spend_spikes.merchant_id` |
| 7 | `not_null` and `accepted_values` on `merchant_spend_spikes.currency` |
| 8 | `not_null` and `expression_is_true` on `stg_merchants.mcc` |
| 9 | `expression_is_true` on `merchant_spend_spikes.week_start` |
| 10 | `tests/assert_transactions_are_fresh.sql` (warning, not failure) |
| 11 | `tests/assert_no_card_notes_or_customer_columns.sql` |
| 12 | `tests/assert_known_answer_week_of_2026_11_23.sql` |
| 13 | `tests/assert_net_spend_matches_finance_control.sql` |

Paths under `tests/` are in the dbt project, `dbt/tests/`.

## Open questions for Priya

1. **"This week" when data is late:** the data stops on 29 Nov. Is "latest
   week with data" right, and should a part week (Monday to yesterday) be
   compared against full weeks, or should we wait for a complete week?
2. **Refunds:** is gross purchase spend right for the rule, or should it be
   net of refunds like finance's figure?
3. **Indian (INR) transactions:** 2 of the 5 merchants flagged today are
   Indian. May INR merchants appear in this output, given the rule that
   Indian data must stay in India?
4. **Card numbers in card notes:** out of scope for this model, but still
   needs escalating (see the profiling report).
