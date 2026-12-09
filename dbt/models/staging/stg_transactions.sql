-- One row per card transaction.
-- The source resends some transactions, so duplicates are removed on txn_id
-- (decision: Priya, profiling review).

with source as (
    select * from {{ source('raw', 'transactions') }}
),

deduplicated as (
    select *
    from source
    qualify row_number() over (partition by txn_id order by txn_ts) = 1
)

select
    txn_id,
    card_id,
    merchant_id,
    txn_ts,
    txn_type,
    currency,
    channel,
    amount,
    txn_ts::date as txn_date,
    date_trunc('week', txn_ts)::date as week_start,
    -- net spend: refunds net off against purchases
    amount as spend_amount
from deduplicated
