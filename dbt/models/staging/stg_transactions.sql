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
    -- Refunds arrive as POSITIVE amounts flagged txn_type = 'REFUND', so they
    -- are subtracted here. Caught by the finance reconciliation test (AC3).
    case when txn_type = 'REFUND' then -amount else amount end as spend_amount
from deduplicated
