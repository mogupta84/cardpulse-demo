-- Criterion 11: net spend per day and currency matches finance's net_spend within 0.01%,
-- for every date and currency in either table. Reads FINANCE_DAILY_CONTROL from the
-- build's own database (CARDPULSE_DEV for the dev target).
with ours as (
    select txn_ts::date as d, currency, sum(net_amount) as net_spend
    from {{ ref('stg_transactions') }}
    group by 1, 2
),

finance as (
    select control_date as d, currency, net_spend
    from {{ source('raw', 'finance_daily_control') }}
)

select coalesce(o.d, f.d) as d, coalesce(o.currency, f.currency) as currency,
       o.net_spend as our_net_spend, f.net_spend as finance_net_spend
from ours o
full outer join finance f
    on o.d = f.d and o.currency = f.currency
where o.d is null
   or f.d is null
   or o.net_spend is null
   or f.net_spend is null
   or abs(o.net_spend - f.net_spend) > 0.0001 * abs(f.net_spend)
