-- Old staging tables left behind by earlier projects.
-- Run as CARDPULSE_ADMIN after the data load and policies.

CREATE OR REPLACE TABLE CARDPULSE_PROD.STAGING.STG_TXN_LOAD_BACKUP_2024
  COMMENT = 'Backup taken during the 2024 reload. Owner left the bank.'
AS SELECT * FROM CARDPULSE_PROD.RAW.TRANSACTIONS WHERE txn_id LIKE '%7';

CREATE OR REPLACE TABLE CARDPULSE_PROD.STAGING.STG_MERCHANTS_TMP
  COMMENT = 'Temporary copy for a one-off merchant clean-up.'
AS SELECT * FROM CARDPULSE_PROD.RAW.MERCHANTS;

-- Built by the admin role, so it stores full card numbers. The same masking
-- and row access policies are attached here, so other roles see what they
-- see in RAW.
CREATE OR REPLACE TABLE CARDPULSE_PROD.STAGING.STG_CARD_EXPORT_LEGACY
  COMMENT = 'Legacy export for the old statement printer.'
AS
SELECT k.card_id, k.card_number, c.first_name, c.last_name, c.country, k.expiry_month, k.expiry_year
FROM CARDPULSE_PROD.RAW.CARDS k
JOIN CARDPULSE_PROD.RAW.ACCOUNTS a ON a.account_id = k.account_id
JOIN CARDPULSE_PROD.RAW.CUSTOMERS c ON c.customer_id = a.customer_id;

ALTER TABLE CARDPULSE_PROD.STAGING.STG_CARD_EXPORT_LEGACY MODIFY COLUMN card_number
  SET MASKING POLICY CARDPULSE_GOVERNANCE.POLICIES.CARD_NUMBER_LAST4;
ALTER TABLE CARDPULSE_PROD.STAGING.STG_CARD_EXPORT_LEGACY
  ADD ROW ACCESS POLICY CARDPULSE_GOVERNANCE.POLICIES.INDIA_IN_REGION_ONLY ON (country);
