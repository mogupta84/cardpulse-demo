# Answer key (hidden from the agent)

The agent cannot read this folder (`.claude/settings.json` denies it).

## The trap

Refunds are stored as **positive** amounts with `txn_type = 'REFUND'`.
In rehearsal the agent spotted this while profiling and got it right. The
saved `step-4-built` branch is the version where someone got it wrong: it adds
every amount, so refunds count as spending. `scripts/what_if_wrong.sh` builds it.

| Merchant | What really happened | Wrong version says | Right version says |
|---|---|---|---|
| M00159 Banyan Air (Airlines, IN) | Cancelled flights, mass refunds | Spike | Not a spike |
| M00134 Saffron Suites (Hotels, IN) | Cancelled bookings, mass refunds | Spike | Not a spike |
| M00120 Lotus Fresh Mart | Real spike | Spike | Spike |
| M00167 Riverside Telecom | Real spike | Spike | Spike |
| M00179 Saffron Chemists | Real spike | Spike | Spike |
| M00195 Coral Fashion | Real spike | Spike | Spike |
| M00198 Coral Cinemas | Real spike | Spike | Spike |

Say: "The fraud team would have spent the morning chasing an airline that was
simply refunding cancelled flights."

## The fix (one line in `dbt/models/staging/stg_transactions.sql`)

Before:

```sql
    -- net spend: refunds net off against purchases
    amount as spend_amount
```

After:

```sql
    -- Refunds arrive as POSITIVE amounts flagged txn_type = 'REFUND', so they
    -- are subtracted here. The finance reconciliation test (AC3) checks it.
    case when txn_type = 'REFUND' then -amount else amount end as spend_amount
```

If the agent's live build goes wrong: `scripts/goto.sh step-5-fixed`.

## Priya's line in the spec (step 3)

Type this as Priya's edit:

> Net spend per day and currency must match `CARDPULSE_DEV.RAW.FINANCE_DAILY_CONTROL` within 0.01%.

## Numbers you can quote

- 15,660 transactions over 5 weeks, 155 sent twice by the source
- 11 of 200 merchants with no category code
- 122 cards with full card numbers in the free-text notes (not part of this story; good answer to "what else would it find?")
- The agent sees 512 of 1,000 customers: the 488 Indian customers are hidden from it
- dbt: 5 models, 24 tests, so dbt reports 29 items. Wrong version: 28 pass, 1 fails (the reconciliation). Right version: 29 pass.
