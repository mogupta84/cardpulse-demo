-- Criterion 8: a missing source mcc shows as UNKNOWN; a present one is kept as is.
select
    coalesce(s.merchant_id, m.merchant_id) as merchant_id,
    s.mcc as source_mcc,
    m.mcc as staged_mcc
from {{ source('raw', 'merchants') }} s
full outer join {{ ref('stg_merchants') }} m
    on s.merchant_id = m.merchant_id
where s.merchant_id is null
   or m.merchant_id is null
   or (s.mcc is null and m.mcc is distinct from 'UNKNOWN')
   or (s.mcc is not null and m.mcc is distinct from s.mcc)
