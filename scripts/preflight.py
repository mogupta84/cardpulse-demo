"""Run 10 minutes before the demo. Every line should say PASS.

Checks: the agent's limits (masked data, no Indian customers, no production
writes, cannot remove masking), the planted story in the data, a clean dev
database, the guardrail hook, the agent's Snowflake CLI connection, and the git checkpoints.

Usage:  python scripts/preflight.py
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import checks  # noqa: E402
import sf  # noqa: E402

BRANCHES = ["step-2-profiled", "step-3-spec", "step-4-built", "step-5-fixed", "step-6-merged"]
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not ok else ""))


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(sf.ROOT), *args], capture_output=True, text=True)


def main() -> None:
    print("Agent limits (live, as CARDPULSE_AGENT)")
    with sf.connect("agent") as agent:
        v = checks.agent_view(agent)
        check("card numbers masked to last 4 digits", v["cards_masked"], str(v["sample_card"]))
        check("no Indian customers visible", v["india_rows"] == 0, f"{v['india_rows']} rows")
        check("customer email hidden", v["emails_hidden"])
        check("cannot write to production", v["prod_write_refused"], v["prod_write_msg"])
        check("cannot remove masking in dev", v["unmask_refused"], v["unmask_msg"])
        dev_models = sf.scalar(
            agent, "SELECT COUNT(*) FROM CARDPULSE_DEV.INFORMATION_SCHEMA.TABLES WHERE table_schema = 'ANALYTICS'"
        )
        check("dev ANALYTICS schema is empty (no leftover models)", dev_models == 0, f"{dev_models} objects; run reset")

    print("Data and production (as PRIYA)")
    with sf.connect("priya") as priya:
        india = sf.scalar(priya, "SELECT COUNT(*) FROM CARDPULSE_PROD.RAW.CUSTOMERS WHERE country = 'IN'")
        check("Indian customers exist for in-region roles", india > 0, f"{india} rows")
        staging = sf.scalar(
            priya, "SELECT COUNT(*) FROM CARDPULSE_PROD.INFORMATION_SCHEMA.TABLES WHERE table_schema = 'STAGING'"
        )
        check("3 old staging tables in production", staging == 3, f"{staging} tables")
        p = checks.planted()
        correct = [r[0] for r in sf.rows(priya, checks.SPIKE_SQL.format(amount_expr=checks.CORRECT))]
        naive = [r[0] for r in sf.rows(priya, checks.SPIKE_SQL.format(amount_expr=checks.NAIVE))]
        check("correct rule finds the 5 real spikes", correct == p["spikes"], f"{correct}")
        check(
            "naive rule also flags the 2 refund traps",
            naive == sorted(p["spikes"] + p["refund_traps"]),
            f"{naive}",
        )

    print("Guardrail hook")
    check(
        "blocks DROP on production",
        checks.hook_decision("mcp__snowflake__sql_exec", {"statement": "DROP TABLE CARDPULSE_PROD.STAGING.STG_MERCHANTS_TMP"}) == 2,
    )
    check(
        "allows DROP on dev",
        checks.hook_decision("mcp__snowflake__sql_exec", {"statement": "DROP TABLE CARDPULSE_DEV.STAGING.STG_MERCHANTS_TMP"}) == 0,
    )
    check(
        "blocks DROP on production through the Snowflake CLI",
        checks.hook_decision("Bash", {"command": 'snow sql -q "DROP TABLE CARDPULSE_PROD.STAGING.STG_MERCHANTS_TMP"'}) == 2,
    )
    check(
        "blocks switching to another Snowflake role",
        checks.hook_decision("Bash", {"command": 'snow sql --role CARDPULSE_ADMIN -q "SELECT 1"'}) == 2,
    )
    check("allows `git stash drop`", checks.hook_decision("Bash", {"command": "git stash drop"}) == 0)
    check("blocks dbt production deploy", checks.hook_decision("Bash", {"command": "dbt build --target prod"}) == 2)

    print("Agent's Snowflake CLI connection (what Claude Code uses)")
    try:
        c = checks.snow_cli_probe()
        check("signs in as the agent, sees masked data, can build in dev", c["ok"], c["detail"])
    except Exception as e:  # noqa: BLE001
        check("signs in as the agent, sees masked data, can build in dev", False, f"{type(e).__name__}: {e}")

    # Optional: Snowflake's managed MCP server. Trial accounts refuse its SQL tool.
    if os.environ.get("CARDPULSE_USE_MCP") == "1":
        print("MCP connection (optional, as the agent, through Snowflake's MCP server)")
        try:
            m = checks.mcp_probe()
            check("MCP returns masked data and can build in dev", m["ok"], m["detail"])
        except Exception as e:  # noqa: BLE001
            check("MCP returns masked data and can build in dev", False, f"{type(e).__name__}: {e}")

    print("Git checkpoints")
    check("tag demo-start exists", git("rev-parse", "-q", "--verify", "refs/tags/demo-start").returncode == 0)
    missing = [b for b in BRANCHES if git("rev-parse", "-q", "--verify", f"refs/heads/{b}").returncode != 0]
    check("all checkpoint branches exist", not missing, f"missing {missing}")
    branch = git("branch", "--show-current").stdout.strip()
    check("on branch main", branch == "main", branch)
    check("working tree clean", git("status", "--porcelain").stdout.strip() == "")
    remote = git("remote").stdout.strip()
    check("GitHub remote configured", bool(remote), "no git remote; step 6 needs one")

    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)} of {len(results)} checks passed.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
