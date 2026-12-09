-- Acceptance criterion 13: daily net spend (purchases minus refunds) per
-- currency matches finance's net_spend within 0.01%, with no day missing on
-- either side.
with ours as (
    select
        txn_date,
        currency,
        sum(iff(txn_type = 'PURCHASE', amount, -amount)) as net_spend
    from {{ ref('stg_transactions') }}
    group by 1, 2
),

finance as (
    select control_date, currency, net_spend
    from {{ source('raw', 'finance_daily_control') }}
)

select
    coalesce(o.txn_date, f.control_date) as day,
    coalesce(o.currency, f.currency) as currency,
    o.net_spend as our_net_spend,
    f.net_spend as finance_net_spend
from ours o
full outer join finance f
    on f.control_date = o.txn_date
   and f.currency = o.currency
where o.net_spend is null
   or f.net_spend is null
   or abs(o.net_spend - f.net_spend) > abs(f.net_spend) * 0.0001
