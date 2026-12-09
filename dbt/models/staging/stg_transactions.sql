-- One row per card transaction. The source repeats some rows exactly;
-- keep one row per txn_id (decided 9 Dec 2026, see docs/profiling-report.md).
with source as (
    select * from {{ source('raw', 'transactions') }}
)

select
    txn_id,
    card_id,
    merchant_id,
    txn_ts,
    txn_ts::date as txn_date,
    -- Monday of the transaction's week, independent of the session's WEEK_START setting
    dateadd(day, 1 - dayofweekiso(txn_ts::date), txn_ts::date) as txn_week_start,
    txn_type,
    amount,
    currency,
    channel,
    auth_code
from source
qualify row_number() over (partition by txn_id order by txn_ts) = 1
