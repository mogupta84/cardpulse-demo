-- Criterion 1: one row per merchant_id and week_start.
select merchant_id, week_start, count(*) as row_count
from {{ ref('merchant_spend_spikes') }}
group by merchant_id, week_start
having count(*) > 1
