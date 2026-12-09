-- Criterion 9 (staging): week_start is the Monday of txn_date's week, and txn_date is
-- the date of txn_ts as stored.
select txn_id, txn_ts, txn_date, week_start
from {{ ref('stg_transactions') }}
where txn_date <> txn_ts::date
   or week_start <> dateadd(day, 1 - dayofweekiso(txn_date), txn_date)
