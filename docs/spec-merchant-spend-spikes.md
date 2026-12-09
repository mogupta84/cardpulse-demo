# Spec: merchant spend spikes

Status: signed off by Priya.

## Purpose

Show the fraud-risk team which merchants had a sudden jump in card spending
in the latest week, so they can check them for fraud or compromise first.

## Consumer and deadline

- Fraud-risk team, read every morning.
- Ready by 07:00 each day. Scheduling is out of scope for this first version.

## Definitions

- **Week:** Monday to Sunday. **This week** is the latest complete week in the data.
- **Spend:** the value of card transactions at the merchant, net of refunds,
  in the merchant's own currency. Duplicates removed (one row per `txn_id`).
- **Spike:** this week's spend is at least 3 times the merchant's average weekly
  spend over the previous 4 weeks.
- Only merchants with at least 20 purchases in the previous 4 weeks are
  considered, so tiny merchants do not show up by chance.

## Output

`merchant_spend_spikes`: one row per spiking merchant with merchant name,
category, country, currency, this week's spend, the previous 4-week average,
and the ratio between them, highest ratio first.

## Acceptance criteria

| # | Criterion | Test |
|---|---|---|
| AC1 | One row per transaction after removing duplicates | `unique` on `stg_transactions.txn_id` |
| AC2 | Every transaction has a known merchant; missing category codes show as `UNKNOWN` | `relationships` and `not_null` |
| AC3 | Net spend per day and currency matches `FINANCE_DAILY_CONTROL` within 0.01% (added by Priya) | `tests/assert_net_spend_reconciles_with_finance.sql` |
| AC4 | Every output row has merchant, currency, spends and ratio filled in | `not_null` on `merchant_spend_spikes` |
| AC5 | No card numbers or customer personal data in any output | Reviewed in the pull request |
