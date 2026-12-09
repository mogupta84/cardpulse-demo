-- Acceptance criterion 11: no model built by this project exposes the card
-- notes column (it can hold unmasked card numbers) or any customer column.
select table_name, column_name
from {{ target.database }}.information_schema.columns
where table_schema = upper('{{ target.schema }}')
  and table_name in ('STG_TRANSACTIONS', 'STG_MERCHANTS', 'MERCHANT_SPEND_SPIKES')
  and column_name in (
      'NOTES', 'CARD_NUMBER', 'CUSTOMER_ID', 'FIRST_NAME', 'LAST_NAME',
      'EMAIL', 'PHONE', 'DATE_OF_BIRTH'
  )
