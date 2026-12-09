-- Net spend and purchase count per merchant per week.

select
    merchant_id,
    week_start,
    currency,
    sum(spend_amount) as net_spend,
    count_if(txn_type = 'PURCHASE') as purchase_count
from {{ ref('stg_transactions') }}
group by merchant_id, week_start, currency
