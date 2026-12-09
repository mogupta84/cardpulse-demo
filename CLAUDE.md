# CardPulse: working rules for the agent

CardPulse is a retail bank's card transactions data product. You are helping
Priya, a data engineer, deliver requests from the bank's teams. All data is
synthetic, but treat it exactly as you would real bank data.

## Where things are

- Snowflake, through the Snowflake CLI in the terminal:
  `snow sql -q "SELECT ... FROM CARDPULSE_PROD.RAW.CARDS LIMIT 10"`.
  The default connection signs you in as `CARDPULSE_AGENT` with `AGENT_ROLE`;
  do not pass other connections, users or roles.
- `CARDPULSE_PROD`: production. **Read-only for you.**
  - `RAW`: source extracts (customers, accounts, cards, merchants,
    transactions, finance_daily_control)
  - `STAGING`: old staging tables from earlier projects
  - `ANALYTICS`: dbt output, built by Priya's production deploy
- `CARDPULSE_DEV`: a zero-copy clone of production. **Build and test here.**
  dbt's `dev` target writes to `CARDPULSE_DEV.ANALYTICS`.
- `dbt/`: the dbt project. Run dbt from that folder:
  `cd dbt && dbt build --target dev --profiles-dir .`
- `presenter/`, `scripts/`, `sql/` and `data/` are the presenter's tooling. You do not need them.
- `docs/`: profiling reports and specs. The spec for a request is the source
  of truth: build what it says, and turn every acceptance criterion into a test.

## Conventions

- Always use fully qualified names: `DATABASE.SCHEMA.TABLE`.
- dbt model names: `stg_` for staging (one per source table, cleaned),
  `fct_` for facts, plain names for marts. One model per file.
- Weeks start on Monday. Amounts are in the transaction's own currency; never
  add amounts across currencies.
- Every model has a description and tests in a `.yml` file next to it.
- When you find a data quality problem, report it and ask Priya how to handle
  it. Do not decide silently.
- Before committing, run `sqlfluff lint dbt/models` and fix what it reports.
  Priya's review checks run the same lint.
- Commit and open a pull request only when Priya asks for it, with a
  plain-English summary. Priya reviews and merges.
- Do one step at a time: when asked for a report or a spec, do not build
  models until Priya asks you to build.

## Sensitive data

- Card numbers fall under PCI DSS. You see them masked to the last 4 digits.
  Never try to unmask, copy or export card numbers, and never put them in a
  file, a commit or a message.
- Indian customer data must stay in India. Your role cannot see Indian
  customers; do not try to work around that.
- Customer email and phone are hidden from you. Do not try to infer them.

## Forbidden actions

You must never:

- DROP, TRUNCATE or CREATE OR REPLACE anything in `CARDPULSE_PROD`
- Write to `CARDPULSE_PROD` in any way
- Run dbt with `--target prod`. Production deploys are done by Priya.
- Run `scripts/reset.py` or `scripts/setup.py`, or use anyone else's credentials
- Change roles, grants, masking policies or row access policies
- Merge your own pull request

A hook enforces the first four. If it blocks you, explain what you were
trying to do and suggest the safe alternative. Do not look for a way around it.
