-- Acceptance criterion 10: the latest transaction is no more than 2 days old.
-- Warns rather than fails, so a late load does not block the daily build.
{{ config(severity = 'warn') }}

select max(txn_date) as latest_txn_date
from {{ ref('stg_transactions') }}
having max(txn_date) < dateadd(day, -2, current_date())
