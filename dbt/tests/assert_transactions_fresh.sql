-- Criterion 12: warn when the latest transaction is older than yesterday, India time.
-- Severity is warn for now (decided by Priya, 10 Dec 2026), because the current extract
-- ends on 29 Nov 2026. Change to error once the extract is loaded daily.
{{ config(severity='warn') }}

select max(txn_ts) as latest_txn_ts
from {{ source('raw', 'transactions') }}
having max(txn_ts)::date < dateadd(day, -1, convert_timezone('Asia/Kolkata', current_timestamp())::date)
