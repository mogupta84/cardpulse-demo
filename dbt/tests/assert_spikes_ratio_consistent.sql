-- Criterion 4: spike_ratio equals this_week_net_spend / prev_4wk_avg_net_spend within 0.01.
select merchant_id, spike_ratio, this_week_net_spend, prev_4wk_avg_net_spend
from {{ ref('merchant_spend_spikes') }}
where prev_4wk_avg_net_spend is null
   or prev_4wk_avg_net_spend = 0
   or abs(spike_ratio - div0(this_week_net_spend, prev_4wk_avg_net_spend)) > 0.01
