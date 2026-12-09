-- Criterion 7: each row's currency matches the merchant's country.
select merchant_id, country, currency
from {{ ref('merchant_spend_spikes') }}
where country is null
   or currency is null
   or not (
       (currency = 'INR' and country = 'IN')
    or (currency = 'SGD' and country = 'SG')
    or (currency = 'AED' and country = 'AE')
)
