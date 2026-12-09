-- One row per merchant. A missing MCC is shown as UNKNOWN
-- (decided 9 Dec 2026, see docs/profiling-report.md).
with source as (
    select * from {{ source('raw', 'merchants') }}
)

select
    merchant_id,
    merchant_name,
    coalesce(mcc, 'UNKNOWN') as mcc,
    category,
    country,
    city
from source
