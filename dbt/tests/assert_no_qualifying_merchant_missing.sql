-- Acceptance criterion 5: no merchant that meets both rules is missing from
-- merchant_spend_spikes. Recomputes the rule a second way (weekly totals
-- with a fixed 4-week calendar) and lists qualifying merchants not in the output.
with weekly as (
    select merchant_id, currency, txn_week_start, sum(amount) as spend, count(*) as purchases
    from {{ ref('stg_transactions') }}
    where txn_type = 'PURCHASE'
    group by 1, 2, 3
),

this_week_start as (
    select max(txn_week_start) as week_start from {{ ref('stg_transactions') }}
),

per_merchant as (
    select
        w.merchant_id,
        w.currency,
        sum(iff(w.txn_week_start = t.week_start, w.spend, 0)) as this_week_spend,
        sum(iff(w.txn_week_start between dateadd(week, -4, t.week_start)
                                     and dateadd(week, -1, t.week_start), w.spend, 0)) as prev_spend,
        sum(iff(w.txn_week_start between dateadd(week, -4, t.week_start)
                                     and dateadd(week, -1, t.week_start), w.purchases, 0)) as prev_purchases
    from weekly w
    cross join this_week_start t
    group by 1, 2
),

expected as (
    select merchant_id, currency
    from per_merchant
    where prev_purchases >= 20
      and this_week_spend * 4 >= 3 * prev_spend
)

select e.*
from expected e
left join {{ ref('merchant_spend_spikes') }} s
    on s.merchant_id = e.merchant_id
   and s.currency = e.currency
where s.merchant_id is null
