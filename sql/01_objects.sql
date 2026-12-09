-- CardPulse production database and raw tables. Run as CARDPULSE_ADMIN.
-- Retention is 0 days so reset can drop and rebuild without storage build-up.

CREATE DATABASE IF NOT EXISTS CARDPULSE_PROD DATA_RETENTION_TIME_IN_DAYS = 0
  COMMENT = 'CardPulse production (synthetic data)';
CREATE SCHEMA IF NOT EXISTS CARDPULSE_PROD.RAW       COMMENT = 'Source extracts, as delivered';
CREATE SCHEMA IF NOT EXISTS CARDPULSE_PROD.STAGING   COMMENT = 'Old staging tables from earlier projects';
CREATE SCHEMA IF NOT EXISTS CARDPULSE_PROD.ANALYTICS COMMENT = 'dbt output';

CREATE OR REPLACE TABLE CARDPULSE_PROD.RAW.CUSTOMERS (
  customer_id   STRING NOT NULL,
  first_name    STRING,
  last_name     STRING,
  email         STRING,
  phone         STRING,
  date_of_birth DATE,
  country       STRING,
  city          STRING,
  segment       STRING,
  created_at    TIMESTAMP_NTZ
) COMMENT = 'Daily extract from core banking';

CREATE OR REPLACE TABLE CARDPULSE_PROD.RAW.ACCOUNTS (
  account_id   STRING NOT NULL,
  customer_id  STRING,
  account_type STRING,
  currency     STRING,
  opened_at    DATE,
  status       STRING
) COMMENT = 'Daily extract from core banking';

CREATE OR REPLACE TABLE CARDPULSE_PROD.RAW.CARDS (
  card_id      STRING NOT NULL,
  account_id   STRING,
  card_number  STRING,
  card_brand   STRING,
  expiry_month NUMBER(2,0),
  expiry_year  NUMBER(4,0),
  status       STRING,
  issued_at    DATE,
  notes        STRING
) COMMENT = 'Daily extract from the card system';

CREATE OR REPLACE TABLE CARDPULSE_PROD.RAW.MERCHANTS (
  merchant_id   STRING NOT NULL,
  merchant_name STRING,
  mcc           STRING,
  category      STRING,
  country       STRING,
  city          STRING
) COMMENT = 'Weekly merchant reference file';

CREATE OR REPLACE TABLE CARDPULSE_PROD.RAW.TRANSACTIONS (
  txn_id      STRING NOT NULL,
  card_id     STRING,
  merchant_id STRING,
  txn_ts      TIMESTAMP_NTZ,
  txn_type    STRING,
  amount      NUMBER(14,2),
  currency    STRING,
  channel     STRING,
  auth_code   STRING
) COMMENT = 'Card transactions from the card system';

CREATE OR REPLACE TABLE CARDPULSE_PROD.RAW.FINANCE_DAILY_CONTROL (
  control_date   DATE,
  currency       STRING,
  net_spend      NUMBER(16,2),
  purchase_count NUMBER(10,0)
) COMMENT = 'Official daily net card spend per currency, from finance';

CREATE OR REPLACE FILE FORMAT CARDPULSE_PROD.RAW.CSV_HEADER
  TYPE = CSV SKIP_HEADER = 1 FIELD_OPTIONALLY_ENCLOSED_BY = '"'
  EMPTY_FIELD_AS_NULL = TRUE NULL_IF = ('');
