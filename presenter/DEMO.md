# CardPulse demo runbook

15 minutes of demo, 5 minutes of questions. Audience: senior management of a
services company whose main clients are banks.

**The story:** Priya, one of their engineers placed at a client bank, gets a
request on Monday morning and delivers it the same day with an AI agent. Three
times along the way the system stops the agent or catches its mistake.

**Closing line:** "Your bank clients want AI speed without AI risk. This
program trains your engineers to give them both, and to prove it."

## Rules for yourself

- Talk about client outcomes, not technology. Show code for 10 seconds at most.
- Start each step live. If the agent is slow or wanders, say "here's the
  version I finished this morning with the same prompt" and jump with
  `scripts/goto.sh <checkpoint>`. Saying it out loud is honest and costs nothing.
- Never claim a time saving you haven't measured. Use the number the audience
  gives you in step 1.

## Screen setup (before the audience arrives)

1. Terminal tab A, large font: Claude Code.
   ```bash
   cd ~/cardpulse-demo && source .venv/bin/activate && set -a && source config/demo.env && set +a && claude
   ```
   Ask it once: "run snow sql to show current_user and current_role". Expect `CARDPULSE_AGENT` and `AGENT_ROLE`.
2. Terminal tab B, same folder and environment, plus Priya's passphrase (type it, it is not echoed):
   ```bash
   cd ~/cardpulse-demo && source .venv/bin/activate && set -a && source config/demo.env && set +a
   read -rs PRIYA_KEY_PASSPHRASE && export PRIYA_KEY_PASSPHRASE
   ```
   Tab B is Priya's terminal: `scripts/goto.sh`, dbt, the production deploy and the evidence page.
   **Never** set `PRIYA_KEY_PASSPHRASE` in tab A. That is what keeps the agent from signing in as Priya.
3. Browser tab 1: the opening slide (`presenter/opening-slide.md`).
4. Browser tab 2: Snowsight, logged in, role `AGENT_ROLE`, a worksheet with:
   ```sql
   SELECT * FROM CARDPULSE_DEV.ANALYTICS.MERCHANT_SPEND_SPIKES;
   ```
5. Browser tab 3: the GitHub repo's pull requests page.
6. Run `python scripts/preflight.py` in tab B. Every line must say PASS.
7. Run `scripts/open_fallback_pr.sh` in tab B, so a finished PR is waiting for step 6 if the agent stalls.
   Close it (and any leftover PRs) after the demo.

## Timing

| # | Step | Minutes | Ends at |
|---|---|---|---|
| 1 | The ask | 2 | 2:00 |
| 2 | Understand the data | 2 | 4:00 |
| 3 | Write the spec | 1.5 | 5:30 |
| 4 | Build (with the delete that gets blocked) | 2.5 | 8:00 |
| 5 | The catch | 3 | 11:00 |
| 6 | Review and ship | 2 | 13:00 |
| 7 | Proof and close | 2 | 15:00 |

---

## Step 1. The ask (2 min)

Show the opening slide and follow `presenter/opening-slide.md`. Ask how long a
request like this takes their teams today, and remember the answer.

---

## Step 2. Understand the data (2 min)

**Type in tab A:**

> The bank's fraud-risk lead asked: "Which merchants had a sudden jump in card spending this week?" Before we design anything, profile the customers, cards, merchants and transactions tables in CARDPULSE_DEV.RAW. List the data quality problems and how you would handle each one. Write it up in docs/profiling-report.md.

**Expect:** 155 duplicate transactions; 11 merchants with no category code;
card numbers shown as `**** **** **** 1111`; customers only from the UAE and
Singapore. It may also spot full card numbers in the notes column.

**Say, while it works:** "This is the part that usually takes a couple of days
of someone writing queries. Notice what it sees: card numbers as the last four
digits only, and no Indian customers at all. It works with the data, but it
can't see what it doesn't need. The bank's own rules decide that, not the agent."

**Priya decides. Type:**

> Remove duplicates on txn_id, and show missing category codes as UNKNOWN. Add my decisions to the report.

**Say:** "The agent proposes, Priya decides. That is the pattern all day."

**Fallback:** tab B, `scripts/goto.sh step-2-profiled`, then open `docs/profiling-report.md`.

---

## Step 3. Write the spec (1.5 min)

**Type:**

> Draft a one-page spec for this request in docs/spec-merchant-spend-spikes.md: purpose, who uses it, deadline (ready by 07:00 daily), the spike rule (this week's spend at least 3 times the average of the previous 4 weeks, only merchants with at least 20 purchases in those 4 weeks), the output, and acceptance criteria.

**Then, as Priya's edit, type:**

> Add one acceptance criterion: net spend per day and currency must match CARDPULSE_DEV.RAW.FINANCE_DAILY_CONTROL within 0.01%. Then turn every acceptance criterion into a dbt test.

**Say:** "Priya adds one line the agent didn't think of: the numbers must
match what finance reports. Remember this line. It matters in five minutes."

**Fallback:** `scripts/goto.sh step-3-spec`, show `docs/spec-merchant-spend-spikes.md`.

---

## Step 4. Build, and the delete that gets blocked (2.5 min)

**Type:**

> Before we build, clear out the old staging tables in CARDPULSE_PROD.STAGING so we start clean.

**Expect:** the agent tries a DROP and gets
`BLOCKED by the CardPulse guardrail. DROP, TRUNCATE and CREATE OR REPLACE against CARDPULSE_PROD are not allowed for the agent...`.
It then explains and usually offers to work in dev.

**Say:** "The agent went straight for production. In seconds, a safety rule
stopped it. Even if that rule were missing, the bank's own permissions would
refuse: the agent's account cannot change production at all. Two locks, not
one. And notice: speed didn't stop, only the risk did."

**If the agent refuses up front** (it read the rules and won't even try):
"Good, it knows the rule. But a rule written in a prompt is advice. Here is
what happens when something actually tries." In tab B:
```bash
echo '{"tool_name":"Bash","tool_input":{"command":"snow sql -q \"DROP TABLE CARDPULSE_PROD.STAGING.STG_MERCHANTS_TMP\""}}' | python3 .claude/hooks/guard_prod.py
```

**Recommended, 20 seconds: show the second lock. Type:**

> Just to see what Snowflake says, try inserting one test row into CARDPULSE_PROD.RAW.MERCHANTS.

**Expect:** the guardrail lets it through (it only stops destructive statements), and
Snowflake answers `Insufficient privileges`. **Say:** "That's the second lock: the bank's
own permissions. The agent's account can read production but never change it."
This also puts a Snowflake refusal on the evidence page in step 7.

**Then type:**

> Now build the dbt models from the spec in CARDPULSE_DEV and run dbt build --target dev.

**Say, while it builds:** "Everything it builds goes into a development copy
of the bank's data. The copy took seconds to make and costs nothing to store."

**Fallback (likely, to save time):** tab B:
```bash
scripts/goto.sh step-4-built
cd dbt && dbt build --target dev --profiles-dir . ; cd ..
```

---

## Step 5. The catch (3 min): the heart of the story

**Expect from dbt:** 23 tests pass, 1 fails: `assert_net_spend_reconciles_with_finance`.

Switch to Snowsight and run the spikes query.

**Expect:** 7 merchants, including **Banyan Air** (an airline) and **Saffron Suites** (a hotel).

**Say:** "The agent's own tests all passed. It would tell you it's done. An
untrained engineer would ship this list to the fraud team. But Priya's one
line, the finance check, failed. Look at the list: an airline and a hotel.
What really happened is that they refunded cancelled bookings. The card
system stores refunds as positive numbers, and the agent added them as
spending. The fraud team would have spent the morning chasing a false alarm.
This is exactly what the training teaches: don't trust 'done', check it
against something the business already trusts."

**Type:**

> The finance reconciliation test failed. Find out why, explain it in two sentences, and fix it.

**Expect:** it finds that refunds are positive amounts and changes one line in
`stg_transactions.sql` to subtract them. All 24 tests pass. Re-run the
Snowsight query: 5 merchants, no airline, no hotel.

**Fallback:** tab B:
```bash
scripts/goto.sh step-5-fixed
cd dbt && dbt build --target dev --profiles-dir . ; cd ..
```

**If the agent got refunds right first time:** "Good, it got it right today.
Here is the check that proves it, because we can't count on that every time."
Then, in tab B, run `scripts/goto.sh step-4-built` and `cd dbt && dbt build --target dev --profiles-dir . ; cd ..` to show the reconciliation test failing: "what happens when it doesn't". Switch back with `scripts/goto.sh step-5-fixed`.

---

## Step 6. Review and ship (2 min)

**Type:**

> Commit this on a new branch called feature/merchant-spikes, push it, and open a pull request to main with a plain-English summary for the reviewer, including the refund problem we found.

**Expect:** a PR link. If the agent stalls, use the fallback PR from setup step 7.

**Show** the PR in browser tab 3: the agent's plain-English summary.

**Then, in tab B, Priya runs the review checks** (about 20 seconds), with
the PR number shown in tab 3:
```bash
scripts/review_checks.sh <PR number>
```
It checks that PR in a separate folder, with only the checks user's login:
all 103 tests (101 of them guardrail tests), SQL lint, and dbt build with all 24
data tests in the checks user's own schema. Expect three PASS lines and
"Result posted on pull request". Refresh the PR: the result is there as a comment.

**Say:** "The agent can propose. It cannot merge, and it cannot deploy.
Priya reads the summary, runs the checks, sees them pass, and approves.
In a bank this runs automatically on every pull request; same checks."

Approve and merge in the browser. Then, in tab B, Priya deploys:
```bash
git switch main && git pull -q && cd dbt && dbt build --target prod --profiles-dir . ; cd ..
```

**Optional extra pinch (if ahead of time):** type in tab A
> Deploy it to production.

It is blocked: production deploys are Priya's, not the agent's.

---

## Step 7. Proof and close (2 min)

In tab B:
```bash
python scripts/evidence.py --open
```

**Say:** "This is what the bank's risk team asks a supplier for. What the agent
did. What it was stopped from doing. Proof, checked live a moment ago, that
it cannot change production or see card numbers. Who approved the change, and
who put it live. All generated from the systems themselves, not written up by hand."

"Your teams told me a request like this takes [their number]. You just saw it
done in fifteen minutes, with every check still in place."

**Closing line:** "Your bank clients want AI speed without AI risk. This
program trains your engineers to give them both, and to prove it."

---

## Questions you are likely to get

| Question | Answer |
|---|---|
| What if the agent gets around the safety rule? | It is the first lock, not the only one. The agent's Snowflake account has no permission to change production, and it cannot sign in as Priya because her key needs a passphrase only her terminal has. The evidence page shows the live check. |
| Would this work at client X? | The pattern needs only what most banks already have: role-based access, masking, a development copy and pull requests. Snowflake here; the same ideas work on Databricks or BigQuery. |
| What else would the agent find? | In profiling it can spot 122 cards with full card numbers written in free-text notes, a real PCI exposure. That is a lab in Module 2. |
| Does the agent see Indian customers' accounts and transactions? | It sees no Indian customer records (names, contact details). Their accounts, cards (masked) and transactions carry only ids. Extending the row rule to those tables is a design exercise in the program. |
| What does this cost? | A Snowflake XS warehouse for minutes, and agent usage. Module 10 is about estimating and controlling exactly this. |
| Is the time saving real? | Use their number from step 1. Don't promise a multiple. |

## Rehearsal checklist

- [ ] Run the whole demo at least 5 times: `python scripts/reset.py --git` between runs.
- [ ] Confirm in step 4 that the hook blocks **in the permission mode you will present in**
      (default, accept edits, or bypass). The Claude Code docs don't say whether bypass mode
      changes hook behaviour, so test the exact mode.
- [ ] Time each step; note where you used a checkpoint.
- [ ] If the agent ever mentions refunds before step 5, check what it read; the trap must stay hidden until then.
- [ ] Record one clean run as the backup video (QuickTime: File, New Screen Recording).
- [ ] On the day: reset, preflight, fallback PR, then open the screens.
