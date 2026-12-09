-- Acceptance criterion 2: daily purchase count per currency matches the
-- finance control table exactly, with no day missing on either side.
with ours as (
    select txn_date, currency, count_if(txn_type = 'PURCHASE') as purchase_count
    from {{ ref('stg_transactions') }}
    group by 1, 2
),

finance as (
    select control_date, currency, purchase_count
    from {{ source('raw', 'finance_daily_control') }}
)

select
    coalesce(o.txn_date, f.control_date) as day,
    coalesce(o.currency, f.currency) as currency,
    o.purchase_count as our_count,
    f.purchase_count as finance_count
from ours o
full outer join finance f
    on f.control_date = o.txn_date
   and f.currency = o.currency
where o.purchase_count is distinct from f.purchase_count
