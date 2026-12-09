-- AC3: net spend per day and currency must match the finance control total
-- within 0.01%. Returns the days that do not match; the test passes when empty.

with model as (
    select
        txn_date,
        currency,
        net_spend
    from {{ ref('fct_daily_spend') }}
),

control as (
    select
        control_date as txn_date,
        currency,
        net_spend
    from {{ source('raw', 'finance_daily_control') }}
)

select
    coalesce(control.txn_date, model.txn_date) as txn_date,
    coalesce(control.currency, model.currency) as currency,
    control.net_spend as finance_net_spend,
    model.net_spend as model_net_spend
from control
full outer join model
    on
        control.txn_date = model.txn_date
        and control.currency = model.currency
where
    model.net_spend is null
    or control.net_spend is null
    or abs(model.net_spend - control.net_spend) > abs(control.net_spend) * 0.0001
