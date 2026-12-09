-- Criterion 2: every flagged merchant has at least 20 purchases in the previous 4 weeks,
-- a positive baseline, and a spike ratio of at least 3.
select merchant_id, prev_4wk_purchases, prev_4wk_avg_net_spend, spike_ratio
from {{ ref('merchant_spend_spikes') }}
where prev_4wk_purchases is null
   or prev_4wk_purchases < 20
   or prev_4wk_avg_net_spend is null
   or prev_4wk_avg_net_spend <= 0
   or spike_ratio is null
   or spike_ratio < 3
