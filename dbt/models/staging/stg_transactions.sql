-- One row per txn_id. Exact duplicate rows are removed (decided by Priya, 10 Dec 2026);
-- assert_raw_duplicates_are_identical fails the build if two rows with one txn_id differ.
-- No card or customer columns: the output is merchant level only.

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
    merchant_id,
    txn_ts,
    txn_ts::date as txn_date,
    dateadd(day, 1 - dayofweekiso(txn_ts::date), txn_ts::date) as week_start,
    txn_type,
    amount,
    iff(txn_type = 'REFUND', -amount, amount) as net_amount,
    currency
from deduplicated
