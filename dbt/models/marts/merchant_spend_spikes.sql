-- Merchants whose spend this week is at least 3x their average weekly spend
-- over the previous 4 weeks (spec: docs/spec-merchant-spend-spikes.md).

with weekly as (
    select * from {{ ref('merchant_weekly_spend') }}
),

latest as (
    select max(week_start) as this_week from weekly
),

summary as (
    select
        weekly.merchant_id,
        weekly.currency,
        sum(iff(weekly.week_start = latest.this_week, weekly.net_spend, 0)) as this_week_spend,
        sum(iff(weekly.week_start < latest.this_week, weekly.net_spend, 0)) / 4 as prior_4wk_avg_spend,
        sum(iff(weekly.week_start < latest.this_week, weekly.purchase_count, 0)) as prior_4wk_purchases
    from weekly
    cross join latest
    where weekly.week_start >= dateadd(week, -4, latest.this_week)
    group by weekly.merchant_id, weekly.currency
)

select
    summary.merchant_id,
    merchants.merchant_name,
    merchants.category,
    merchants.country,
    summary.currency,
    latest.this_week as week_start,
    summary.this_week_spend,
    round(summary.prior_4wk_avg_spend, 2) as prior_4wk_avg_spend,
    round(summary.this_week_spend / nullif(summary.prior_4wk_avg_spend, 0), 1) as spike_ratio
from summary
inner join {{ ref('stg_merchants') }} as merchants
    on summary.merchant_id = merchants.merchant_id
cross join latest
where
    summary.prior_4wk_purchases >= 20
    and summary.prior_4wk_avg_spend > 0
    and summary.this_week_spend >= 3 * summary.prior_4wk_avg_spend
order by spike_ratio desc
