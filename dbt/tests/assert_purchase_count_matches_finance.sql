-- Criterion 10: purchase count per day and currency equals finance's purchase_count,
-- for every date and currency in either table.
with ours as (
    select txn_ts::date as d, currency, count_if(txn_type = 'PURCHASE') as purchases
    from {{ ref('stg_transactions') }}
    group by 1, 2
),

finance as (
    select control_date as d, currency, purchase_count
    from {{ source('raw', 'finance_daily_control') }}
)

select coalesce(o.d, f.d) as d, coalesce(o.currency, f.currency) as currency,
       o.purchases, f.purchase_count
from ours o
full outer join finance f
    on o.d = f.d and o.currency = f.currency
where o.d is null
   or f.d is null
   or o.purchases is null
   or f.purchase_count is null
   or o.purchases <> f.purchase_count
