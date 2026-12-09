-- A missing mcc is shown as UNKNOWN; it is never filled from the category
-- (decided by Priya, 10 Dec 2026).

select
    merchant_id,
    merchant_name,
    coalesce(mcc, 'UNKNOWN') as mcc,
    category,
    country,
    city
from {{ source('raw', 'merchants') }}
