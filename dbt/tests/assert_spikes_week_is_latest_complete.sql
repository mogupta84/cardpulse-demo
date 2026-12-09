-- Criterion 9: week_start is a Monday and is the latest complete week in the data.
with latest as (
    select max(txn_ts)::date as d from {{ ref('stg_transactions') }}
),

this_week as (
    select dateadd(day, -6, dateadd(day, -mod(dayofweekiso(d), 7), d)) as ws from latest
)

select s.merchant_id, s.week_start, w.ws as expected_week_start
from {{ ref('merchant_spend_spikes') }} s
cross join this_week w
where dayofweekiso(s.week_start) <> 1
   or s.week_start <> w.ws
