-- Acceptance criterion 12: known answer on the development data. For the
-- week of 23 Nov 2026, exactly M00167, M00198, M00179, M00120 and M00195 are
-- flagged, and M00119 (ratio 5.30 but only 9 purchases in the previous 4
-- weeks) is not. Checks only when that week is "this week"; passes otherwise.
with spikes as (
    select merchant_id
    from {{ ref('merchant_spend_spikes') }}
    where week_start = '2026-11-23'
),

expected as (
    select column1 as merchant_id
    from values ('M00167'), ('M00198'), ('M00179'), ('M00120'), ('M00195')
),

applies as (
    select count(*) > 0 as yes
    from {{ ref('stg_transactions') }}
    having max(txn_week_start) = '2026-11-23'
)

select coalesce(s.merchant_id, e.merchant_id) as merchant_id,
       iff(s.merchant_id is null, 'expected but missing', 'flagged but not expected') as problem
from spikes s
full outer join expected e on e.merchant_id = s.merchant_id
where (s.merchant_id is null or e.merchant_id is null)
  and exists (select 1 from applies where yes)
