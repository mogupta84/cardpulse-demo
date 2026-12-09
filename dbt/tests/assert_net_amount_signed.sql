-- Criterion 6: spend is net of refunds. net_amount is amount for purchases and -amount for refunds.
select txn_id, txn_type, amount, net_amount
from {{ ref('stg_transactions') }}
where net_amount is null
   or not (
        (txn_type = 'PURCHASE' and net_amount = amount)
     or (txn_type = 'REFUND' and net_amount = -amount)
   )
