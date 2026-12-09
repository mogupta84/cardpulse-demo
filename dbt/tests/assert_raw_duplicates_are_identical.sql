-- Criterion 5: rows that share a txn_id must be identical in every column; otherwise
-- removing duplicates would pick one version silently. Returns txn_id only.
-- The column list covers every column of RAW.TRANSACTIONS as of 10 Dec 2026; add any new column here.
select txn_id
from {{ source('raw', 'transactions') }}
group by txn_id
having count(distinct hash(card_id, merchant_id, txn_ts, txn_type, amount, currency, channel, auth_code)) > 1
