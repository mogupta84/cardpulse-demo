-- One row per merchant. Missing category codes show as UNKNOWN
-- (decision: Priya, profiling review).

select
    merchant_id,
    merchant_name,
    category,
    country,
    city,
    coalesce(mcc, 'UNKNOWN') as mcc
from {{ source('raw', 'merchants') }}
