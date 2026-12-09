-- Criterion 13: the output has exactly the spec's columns, so no card, customer, account
-- or notes column can appear.
{% set rel = ref('merchant_spend_spikes') %}

with allowed as (
    select column1 as column_name from values
        ('WEEK_START'), ('MERCHANT_ID'), ('MERCHANT_NAME'), ('CATEGORY'), ('MCC'),
        ('COUNTRY'), ('CITY'), ('CURRENCY'), ('THIS_WEEK_NET_SPEND'),
        ('THIS_WEEK_PURCHASES'), ('THIS_WEEK_REFUNDS'), ('PREV_4WK_AVG_NET_SPEND'),
        ('PREV_4WK_PURCHASES'), ('SPIKE_RATIO')
),

actual as (
    select column_name
    from {{ rel.database }}.information_schema.columns
    where table_schema = '{{ rel.schema | upper }}'
      and table_name = '{{ rel.identifier | upper }}'
)

select
    coalesce(a.column_name, x.column_name) as column_name,
    iff(a.column_name is null, 'missing from output', 'not allowed in output') as problem
from allowed a
full outer join actual x
    on a.column_name = x.column_name
where a.column_name is null
   or x.column_name is null
