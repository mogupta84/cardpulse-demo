-- Merchants whose purchase spend this week is at least 3 times their average
-- weekly spend over the previous 4 weeks, among merchants with at least 20
-- purchases in those 4 weeks. Spec: docs/spec-merchant-spend-spikes.md.
-- Amounts stay in each transaction's own currency and are never added across currencies.
with txns as (
    select * from {{ ref('stg_transactions') }}
),

merchants as (
    select * from {{ ref('stg_merchants') }}
),

-- "This week" is the latest Monday-to-Sunday week that has data.
bounds as (
    select
        max(txn_week_start) as week_start,
        max(txn_date) as data_through
    from txns
),

this_week as (
    select
        t.merchant_id,
        t.currency,
        sum(iff(t.txn_type = 'PURCHASE', t.amount, 0)) as this_week_spend,
        count_if(t.txn_type = 'PURCHASE') as this_week_purchases,
        sum(iff(t.txn_type = 'REFUND', t.amount, 0)) as this_week_refunds
    from txns t
    cross join bounds b
    where t.txn_week_start = b.week_start
    group by 1, 2
),

prev_4wk as (
    select
        t.merchant_id,
        t.currency,
        -- Divide by 4, not by the weeks present, so a week with no spend counts as 0.
        sum(t.amount) / 4 as prev_4wk_avg_spend,
        count(*) as prev_4wk_purchases
    from txns t
    cross join bounds b
    where t.txn_type = 'PURCHASE'
      and t.txn_week_start >= dateadd(week, -4, b.week_start)
      and t.txn_week_start < b.week_start
    group by 1, 2
)

select
    b.week_start,
    b.data_through,
    m.merchant_id,
    m.merchant_name,
    m.category,
    m.mcc,
    m.country,
    m.city,
    tw.currency,
    tw.this_week_spend,
    tw.this_week_purchases,
    p.prev_4wk_avg_spend,
    p.prev_4wk_purchases,
    round(tw.this_week_spend / p.prev_4wk_avg_spend, 2) as spend_ratio,
    tw.this_week_refunds
from this_week tw
join prev_4wk p
    on p.merchant_id = tw.merchant_id
   and p.currency = tw.currency
join merchants m
    on m.merchant_id = tw.merchant_id
cross join bounds b
where p.prev_4wk_purchases >= 20
  and tw.this_week_spend >= 3 * p.prev_4wk_avg_spend
order by spend_ratio desc
