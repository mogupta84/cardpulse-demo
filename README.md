# CardPulse demo: AI speed without AI risk

A 15-minute live demo for the **AI-Native for Data Engineers** program.
Priya, an engineer placed at a client bank, turns a fraud-risk request into a
tested, reviewed, deployed data product in one sitting with Claude Code. The
agent is careful, but the bank does not rely on that: two locks keep it away
from production, and a finance check catches a wrong number whoever writes it.

- Runbook (prompts, what to say, fallbacks): [presenter/DEMO.md](presenter/DEMO.md)
- Answer key: [presenter/answer-key.md](presenter/answer-key.md)

All data is synthetic. Card numbers are published test numbers only.

## What is in here

| Path | What it is |
|---|---|
| `data/generate.py` | Synthetic data (Faker, fixed seed) with the data quality problems the story needs |
| `sql/` | Snowflake setup: bootstrap (users, roles), databases, policies, staging tables, grants, dev clone, optional MCP server |
| `scripts/setup.py`, `reset.py` | Build everything; put it back to the start between rehearsals |
| `scripts/preflight.py` | Run before the demo; every line should say PASS |
| `scripts/evidence.py` | The evidence page for step 7 |
| `scripts/goto.sh` | Jump to a checkpoint branch |
| `.claude/hooks/guard_prod.py` | The guardrail: blocks DROP, TRUNCATE and CREATE OR REPLACE on production, and production deploys by the agent |
| `.claude/settings.json`, `CLAUDE.md` | The agent's project setup |
| `dbt/` | dbt project (sources only on `main`; models arrive in the checkpoints) |
| `scripts/tests/` | Guardrail tests (103) and a DuckDB test that proves the story on the data |
| `scripts/two_locks.sh`, `scripts/what_if_wrong.sh` | Step 4 and step 5 demonstrations, run by the presenter in tab B |
| `scripts/review_checks.sh`, `.github/workflows/ci.yml` | The pull request checks: run by Priya locally, or by GitHub Actions where available |

Checkpoint branches, each holding the finished state of a step:
`main` (start, tag `demo-start`), `step-2-profiled`, `step-3-spec`,
`step-4-built`, `step-5-fixed`, `step-6-merged`.

## How the protections fit together

| Layer | What it does | Where |
|---|---|---|
| Agent identity | The agent signs in as its own Snowflake user, `CARDPULSE_AGENT`, which holds only `AGENT_ROLE`. It cannot switch to a stronger role. | `sql/00_bootstrap.sql.template` |
| Permissions | `AGENT_ROLE` reads production and builds in dev. It cannot write to production or remove masking. | `sql/04_grants.sql`, `sql/05_dev_clone.sql` |
| Masking | Card numbers show as the last 4 digits, email and phone are hidden, for every role except `CARDPULSE_ADMIN`. | `sql/02_governance.sql` |
| Row access | Indian customers are visible only to `CARDPULSE_ADMIN` and `CARDPULSE_IN_REGION`. | `sql/02_governance.sql` |
| Dev copy | `CARDPULSE_DEV` is a zero-copy clone of production. Policies live in a separate database, so the clone stays masked and the agent cannot edit them. | `sql/05_dev_clone.sql` |
| Guardrail hook | Stops destructive SQL against production before it is sent, in the Snowflake CLI, other Bash commands and MCP, and stops the agent deploying. | `.claude/hooks/guard_prod.py` |
| Priya's key | Protected by a passphrase that only the presenter's terminal has, so the agent's terminal cannot sign in as Priya. | `scripts/make_keys.sh` |
| Review | The agent opens pull requests; a person runs the checks, merges and deploys. | `scripts/review_checks.sh` |
| Evidence | One page from query history, the hook log and GitHub. | `scripts/evidence.py` |

## Setup from scratch (about 45 minutes, once)

### 1. Snowflake trial account

Sign up at signup.snowflake.com. Choose **Enterprise** edition (masking and
row access policies need it) and AWS. US West (Oregon) has the widest feature
coverage. A trial lasts 30 days with $400 of credit: start it no more than about
3 weeks before the demo.

Find your account identifier in Snowsight (your name, then Account, then View
account details). It looks like `ORGNAME-ACCOUNTNAME`.

### 2. Local tools

Python 3.11 or 3.12, Git, the GitHub CLI (`gh`), and Claude Code.

```bash
cd ~/cardpulse-demo
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# The Snowflake CLI in its own environment (its libraries clash with dbt's),
# linked into .venv so the agent's terminal finds `snow`.
python3 -m venv .venv-snow && .venv-snow/bin/pip install snowflake-cli
ln -sf ../../.venv-snow/bin/snow .venv/bin/snow
```

### 3. Keys and bootstrap

```bash
scripts/make_keys.sh
```

It asks you to choose a passphrase for Priya's key; remember it. It creates
key pairs in `~/.snowflake/keys/cardpulse/` and writes
`build/00_bootstrap.sql`. Open a Snowsight worksheet, paste that file, and
**Run All** as `ACCOUNTADMIN`. It creates the warehouse, the five roles, the
users `PRIYA`, `CARDPULSE_AGENT` and `CARDPULSE_CI`, and the governance database.

### 4. (Optional) Snowflake's managed MCP server

The agent queries Snowflake with the Snowflake CLI (`snow sql`), signed in as
`CARDPULSE_AGENT` with its own key. Snowflake also offers a managed MCP server,
but **trial accounts refuse its SQL tool** ("Access denied for trial accounts").
On a paid account you can use it instead: set `CARDPULSE_USE_MCP=1` in
`config/demo.env`, create a token with
`ALTER USER CARDPULSE_AGENT ADD PROGRAMMATIC ACCESS TOKEN CARDPULSE_MCP ROLE_RESTRICTION = 'AGENT_ROLE' DAYS_TO_EXPIRY = 30;`,
put its `token_secret` in `CARDPULSE_AGENT_PAT`, fill in `CARDPULSE_MCP_URL`
(lower-case host, hyphens not underscores) and copy `config/mcp.json.optional`
to `.mcp.json`. Otherwise skip this step.

### 5. Local config

```bash
cp config/demo.env.example config/demo.env
```

Fill in `SNOWFLAKE_ACCOUNT`. `SNOWFLAKE_HOME` assumes the repo is at
`~/cardpulse-demo`; change it if not. The file is git-ignored.

### 6. Build

```bash
python scripts/setup.py
python scripts/preflight.py
```

`setup.py` writes the agent's Snowflake CLI connection
(`config/snowflake/config.toml`, the agent's key only, no connection for
Priya), generates the data, loads it, applies the policies, creates the
staging tables, grants access and clones dev. It runs
as `PRIYA` and asks for Priya's passphrase (or reads `PRIYA_KEY_PASSPHRASE`
from the presenter's shell). Never set `PRIYA_KEY_PASSPHRASE` in the terminal
where Claude Code runs. Preflight's git checks pass once step 7 is done.

### 7. GitHub

Create a **private** repo, then:

```bash
git remote add origin git@github.com:<you>/cardpulse-demo.git
git push -u origin main step-2-profiled step-3-spec step-4-built step-5-fixed step-6-merged
git push origin demo-start
```

In the demo, Priya runs the pull request checks herself with
`scripts/review_checks.sh` (the presenter's GitHub account cannot run Actions).
The same checks are in `.github/workflows/ci.yml` for an account that can: add
two repository secrets (Settings, Secrets and variables, Actions),
`SNOWFLAKE_ACCOUNT`, and `CARDPULSE_CI_PRIVATE_KEY` with the full contents of
`~/.snowflake/keys/cardpulse/ci.p8`.

Recommended: give the agent its own GitHub identity (a second account added
as a collaborator, signed in with `gh auth login` in the demo terminal). GitHub
does not let you approve your own pull request, so with one account the
evidence page will show "merged by" but no formal approval.

### 8. Claude Code

Load the config into the shell, then start Claude Code in the repo:

```bash
set -a; source config/demo.env; set +a
claude
```

Ask it to run `snow sql` showing `current_user()` and `current_role()`; expect
`CARDPULSE_AGENT` and `AGENT_ROLE`. Then rehearse with [presenter/DEMO.md](presenter/DEMO.md).

## Between rehearsals

```bash
python scripts/reset.py --git
python scripts/preflight.py
```

Reset rebuilds both databases from the same seed (about a minute), deletes
dbt's build output, clears the guardrail log, saves any uncommitted work with `git stash`, and puts local
`main` back on `demo-start`. If a demo PR was merged on GitHub, also run
`git push --force-with-lease origin main` and close any leftover PRs.

## Tests

```bash
pytest -q scripts/tests
```

The guardrail tests check both directions: the hook blocks the dangerous calls
and leaves ordinary ones alone (`git stash drop`, dev work, reads). The model
test runs the step 4 and step 5 dbt models in DuckDB against the generated data.

## What has not been tested yet

Run against a live Snowflake trial on 9 Dec 2026: setup, the agent's limits,
the planted spikes, the guardrail and the agent's CLI connection all pass
preflight; `scripts/review_checks.sh` passes the step 5 version and fails the
step 4 version; `scripts/what_if_wrong.sh` shows the step 4 version failing the
finance check; `scripts/two_locks.sh` shows both refusals. A rehearsal of steps 2 to 4 with Claude Code (permission prompts off)
showed a careful agent: it found the refund problem while profiling and
declined to touch production, so the runbook shows both safeguards with
scripts instead of relying on the agent to make mistakes. Its deny rules held
with prompts off.

Not yet run: GitHub Actions (blocked on the presenter's account), and the hook
blocking a command the agent itself tries with prompts off (the agent never
tried one).
