-- Net card spend per day and currency. Reconciled with finance (AC3).

select
    txn_date,
    currency,
    sum(spend_amount) as net_spend,
    count_if(txn_type = 'PURCHASE') as purchase_count
from {{ ref('stg_transactions') }}
group by txn_date, currency
