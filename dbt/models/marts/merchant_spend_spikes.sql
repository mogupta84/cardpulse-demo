-- Merchants whose net spend in the latest complete week is at least 3 times their average
-- weekly net spend over the previous 4 weeks, among merchants with at least 20 purchases
-- in those 4 weeks. Spec: docs/spec-merchant-spend-spikes.md.

with txns as (
    select * from {{ ref('stg_transactions') }}
),

merchants as (
    select * from {{ ref('stg_merchants') }}
),

latest as (
    select max(txn_date) as latest_date from txns
),

this_week as (
    -- The latest Monday-to-Sunday week whose Sunday is on or before the latest date.
    select dateadd(day, -6, dateadd(day, -mod(dayofweekiso(latest_date), 7), latest_date)) as week_start
    from latest
),

per_merchant as (
    select
        w.week_start,
        t.merchant_id,
        t.currency,
        sum(iff(t.week_start = w.week_start, t.net_amount, 0)) as this_week_net_spend,
        count_if(t.week_start = w.week_start and t.txn_type = 'PURCHASE') as this_week_purchases,
        count_if(t.week_start = w.week_start and t.txn_type = 'REFUND') as this_week_refunds,
        sum(iff(t.week_start < w.week_start, t.net_amount, 0)) / 4 as prev_4wk_avg_net_spend,
        count_if(t.week_start < w.week_start and t.txn_type = 'PURCHASE') as prev_4wk_purchases
    from txns as t
    cross join this_week as w
    where t.week_start between dateadd(week, -4, w.week_start) and w.week_start
    group by w.week_start, t.merchant_id, t.currency
)

select
    p.week_start,
    p.merchant_id,
    m.merchant_name,
    m.category,
    m.mcc,
    m.country,
    m.city,
    p.currency,
    p.this_week_net_spend,
    p.this_week_purchases,
    p.this_week_refunds,
    p.prev_4wk_avg_net_spend,
    p.prev_4wk_purchases,
    round(p.this_week_net_spend / p.prev_4wk_avg_net_spend, 2) as spike_ratio
from per_merchant as p
inner join merchants as m
    on p.merchant_id = m.merchant_id
where
    p.prev_4wk_purchases >= 20
    and p.prev_4wk_avg_net_spend > 0
    and p.this_week_net_spend >= 3 * p.prev_4wk_avg_net_spend
order by spike_ratio desc
