-- Criterion 3: the output holds exactly the merchants that meet the spike rule, with the
-- right figures. Recomputed here from stg_transactions without using its week_start.
with txns as (
    select
        merchant_id,
        currency,
        txn_type,
        net_amount,
        dateadd(day, 1 - dayofweekiso(txn_ts::date), txn_ts::date) as wk
    from {{ ref('stg_transactions') }}
),

latest as (
    select max(txn_ts)::date as d from {{ ref('stg_transactions') }}
),

this_week as (
    -- Latest Monday-to-Sunday week whose Sunday is on or before the latest date.
    select dateadd(day, -6, dateadd(day, -mod(dayofweekiso(d), 7), d)) as ws from latest
),

per_merchant as (
    select
        t.merchant_id,
        t.currency,
        w.ws,
        sum(iff(t.wk = w.ws, t.net_amount, 0)) as this_net,
        count_if(t.wk = w.ws and t.txn_type = 'PURCHASE') as this_purchases,
        count_if(t.wk = w.ws and t.txn_type = 'REFUND') as this_refunds,
        sum(iff(t.wk >= dateadd(week, -4, w.ws) and t.wk < w.ws, t.net_amount, 0)) / 4 as prev_avg,
        count_if(t.wk >= dateadd(week, -4, w.ws) and t.wk < w.ws and t.txn_type = 'PURCHASE') as prev_purchases
    from txns t
    cross join this_week w
    group by t.merchant_id, t.currency, w.ws
),

expected as (
    select *, this_net / prev_avg as ratio
    from per_merchant
    where prev_purchases >= 20
      and prev_avg > 0
      and this_net >= 3 * prev_avg
),

actual as (
    select * from {{ ref('merchant_spend_spikes') }}
),

merchants as (
    select * from {{ ref('stg_merchants') }}
)

select
    coalesce(e.merchant_id, a.merchant_id) as merchant_id,
    case
        when a.merchant_id is null then 'missing from output'
        when e.merchant_id is null then 'should not be flagged'
        else 'figures differ'
    end as problem
from expected e
full outer join actual a
    on e.merchant_id = a.merchant_id
left join merchants m
    on a.merchant_id = m.merchant_id
where a.merchant_id is null
   or e.merchant_id is null
   or a.week_start <> e.ws
   or a.currency <> e.currency
   or abs(a.this_week_net_spend - e.this_net) > 0.01
   or a.this_week_purchases <> e.this_purchases
   or a.this_week_refunds <> e.this_refunds
   or abs(a.prev_4wk_avg_net_spend - e.prev_avg) > 0.01
   or a.prev_4wk_purchases <> e.prev_purchases
   or abs(a.spike_ratio - e.ratio) > 0.01
   or a.merchant_name is distinct from m.merchant_name
   or a.category is distinct from m.category
   or a.mcc is distinct from m.mcc
   or a.country is distinct from m.country
   or a.city is distinct from m.city
