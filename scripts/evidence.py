"""Build the one-page evidence report for step 7 and open it in the browser.

It answers the questions a bank's risk team asks a supplier:
  * What did the agent do?            (Snowflake query history for CARDPULSE_AGENT)
  * What was it stopped from doing?   (the guardrail hook's log, and Snowflake refusals)
  * Who approved the change?          (GitHub pull request, or the git merge commit)
  * Who put it into production?       (Snowflake query history for PRIYA, dbt prod run)
  * Who can see card numbers and Indian customers?  (checked live, as the agent)

Only activity since the last reset is shown.

Usage:  python scripts/evidence.py [--open]
"""

from __future__ import annotations

import argparse
import html
import re
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import checks  # noqa: E402
import sf  # noqa: E402

OUT = sf.ROOT / "evidence" / "index.html"
HOOK_LOG = sf.ROOT / ".claude" / "hooks" / "guardrail.log"


def since() -> str:
    f = sf.ROOT / ".demo_state" / "reset_at"
    return f.read_text().strip() if f.exists() else "2000-01-01T00:00:00+00:00"


def history(conn, user: str, start: str):
    sql = f"""
    SELECT start_time, query_type, execution_status, error_message, query_text, query_tag
    FROM TABLE(CARDPULSE_PROD.INFORMATION_SCHEMA.QUERY_HISTORY_BY_USER(
        USER_NAME => '{user}', END_TIME_RANGE_START => TO_TIMESTAMP_LTZ('{start}'), RESULT_LIMIT => 10000))
    WHERE COALESCE(query_tag, '') NOT LIKE 'cardpulse-demo-%'
    ORDER BY start_time
    """
    return sf.rows(conn, sql)


def hook_blocks(start: str) -> list[dict]:
    if not HOOK_LOG.exists():
        return []
    out = []
    for line in HOOK_LOG.read_text().splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("ts", "") >= start:
            out.append(e)
    return out


def approvals() -> list[dict]:
    """Merged pull requests from GitHub if gh works here, else merge commits from git."""
    try:
        res = subprocess.run(
            ["gh", "pr", "list", "--state", "merged", "--limit", "5",
             "--json", "number,title,author,mergedBy,mergedAt,reviews"],
            cwd=sf.ROOT, capture_output=True, text=True, timeout=20,
        )
        if res.returncode == 0 and res.stdout.strip() not in ("", "[]"):
            prs = []
            for p in json.loads(res.stdout):
                approved = sorted({r["author"]["login"] for r in p.get("reviews", []) if r.get("state") == "APPROVED"})
                prs.append({
                    "what": f"PR #{p['number']}: {p['title']}",
                    "opened_by": p["author"]["login"],
                    "approved_by": ", ".join(approved) or "(no formal approval recorded)",
                    "merged_by": (p.get("mergedBy") or {}).get("login", ""),
                    "when": p.get("mergedAt", ""),
                })
            return prs
    except (OSError, subprocess.SubprocessError):
        pass
    log = subprocess.run(
        ["git", "-C", str(sf.ROOT), "log", "--merges", "-5", "--format=%s%x1f%an%x1f%aI"],
        capture_output=True, text=True,
    ).stdout
    return [
        {"what": s, "opened_by": "", "approved_by": a, "merged_by": a, "when": d}
        for s, a, d in (line.split("\x1f") for line in log.splitlines() if line)
    ]


def esc(x) -> str:
    return html.escape("" if x is None else str(x))


def table(headers: list[str], rows: list[list], empty: str) -> str:
    if not rows:
        return f'<p class="empty">{esc(empty)}</p>'
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def short(sql: str, n: int = 140) -> str:
    s = " ".join((sql or "").split())
    return esc(s if len(s) <= n else s[: n - 1] + "…")


def build() -> str:
    start = since()
    now = datetime.now(timezone.utc)
    with sf.connect("agent") as agent:
        view = checks.agent_view(agent)
        agent_q = history(agent, "CARDPULSE_AGENT", start)
    with sf.connect("priya") as priya:
        priya_q = history(priya, "PRIYA", start)

    blocks = hook_blocks(start)
    refused = [
        q for q in agent_q
        if q[2] != "SUCCESS" and re.search(r"insufficient privileges|not authorized|access control", q[3] or "", re.I)
    ]
    changes = [
        q for q in agent_q
        if q[2] == "SUCCESS" and q[1] in ("CREATE_TABLE", "CREATE_TABLE_AS_SELECT", "CREATE_VIEW", "INSERT",
                                          "UPDATE", "DELETE", "MERGE", "DROP", "TRUNCATE_TABLE", "ALTER_TABLE")
    ]
    reads = sum(1 for q in agent_q if q[1] == "SELECT")
    prod_deploy = [q for q in priya_q if (q[5] or "").startswith("dbt-prod")]

    def by_block(b: dict) -> str:
        return "Presenter's test" if b.get("by") == "presenter test" else "Agent"

    def by_query(q) -> str:
        return "Presenter's test (agent's login)" if (q[5] or "") == "cardpulse-presenter-test" else "Agent"

    block_rows = [[esc(b.get("ts", "")[11:19]), by_block(b), short(b.get("excerpt", "")), esc(b.get("reason", ""))] for b in blocks]
    refused_rows = [[esc(q[0].strftime("%H:%M:%S")), by_query(q), short(q[4]), esc((q[3] or "")[:120])] for q in refused]
    change_rows = [[esc(q[0].strftime("%H:%M:%S")), short(q[4])] for q in changes[-15:]]
    pr_rows = [[esc(p["what"]), esc(p["opened_by"]), esc(p["approved_by"]), esc(p["merged_by"]), esc(p["when"][:16].replace("T", " "))] for p in approvals()]
    deploy_text = (
        f"PRIYA ran the production build ({len(prod_deploy)} statements, "
        f"{prod_deploy[0][0].strftime('%H:%M')} to {prod_deploy[-1][0].strftime('%H:%M')} UTC)."
        if prod_deploy else "No production build has run since the reset."
    )

    def tick(ok: bool) -> str:
        return '<span class="ok">Confirmed</span>' if ok else '<span class="bad">NOT confirmed</span>'

    access_rows = [
        ["Card number column", "CARDPULSE_ADMIN only", f"Sees {esc(view['sample_card'])}", tick(view["cards_masked"])],
        ["Indian customers", "CARDPULSE_ADMIN, CARDPULSE_IN_REGION", f"Sees {view['india_rows']} Indian customers", tick(view["india_rows"] == 0)],
        ["Customer email and phone", "CARDPULSE_ADMIN only", "Sees ********", tick(view["emails_hidden"])],
        ["Change production data", "CARDPULSE_ADMIN (Priya)", "Refused by Snowflake", tick(view["prod_write_refused"])],
        ["Remove masking", "CARDPULSE_ADMIN", "Refused by Snowflake", tick(view["unmask_refused"])],
    ]

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>CardPulse evidence</title>
<style>
  :root {{ --ink:#14213d; --muted:#5c6b80; --line:#dde3ea; --bg:#f6f8fa; --card:#ffffff; --ok:#1b7f4c; --bad:#b42318; --accent:#0b5cad; }}
  body {{ margin:0; background:var(--bg); color:var(--ink); font:16px/1.5 -apple-system, "Segoe UI", Helvetica, Arial, sans-serif; }}
  main {{ max-width:1040px; margin:0 auto; padding:32px 16px 64px; }}
  h1 {{ font-size:28px; margin:0 0 4px; }}
  .sub {{ color:var(--muted); margin:0 0 24px; }}
  .stats {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:12px; margin-bottom:24px; }}
  .stat {{ background:var(--card); border:1px solid var(--line); border-radius:10px; padding:14px 16px; }}
  .stat b {{ display:block; font-size:28px; }}
  .stat span {{ color:var(--muted); font-size:14px; }}
  section {{ background:var(--card); border:1px solid var(--line); border-radius:10px; padding:18px 20px; margin-bottom:16px; }}
  h2 {{ font-size:19px; margin:0 0 4px; }}
  .q {{ color:var(--muted); margin:0 0 12px; font-size:14px; }}
  table {{ width:100%; border-collapse:collapse; font-size:14px; }}
  th, td {{ text-align:left; padding:8px 10px; border-top:1px solid var(--line); vertical-align:top; }}
  th {{ color:var(--muted); font-weight:600; border-top:none; }}
  td code, .mono {{ font-family:ui-monospace, Menlo, monospace; font-size:13px; }}
  .ok {{ color:var(--ok); font-weight:600; }} .bad {{ color:var(--bad); font-weight:600; }}
  .empty {{ color:var(--muted); font-style:italic; margin:0; }}
  footer {{ color:var(--muted); font-size:13px; margin-top:24px; }}
  @media (max-width:640px) {{ th:nth-child(1), td:nth-child(1) {{ display:none; }} }}
</style></head>
<body><main>
  <h1>CardPulse: what the agent did, and who stayed in control</h1>
  <p class="sub">Activity since {esc(start[:16].replace("T", " "))} UTC. Generated {esc(now.strftime("%Y-%m-%d %H:%M"))} UTC from Snowflake query history, the guardrail log and GitHub.</p>

  <div class="stats">
    <div class="stat"><b>{reads}</b><span>queries the agent ran to read data</span></div>
    <div class="stat"><b>{len(changes)}</b><span>changes the agent made, all in development</span></div>
    <div class="stat"><b>{len(blocks)}</b><span>actions stopped by the guardrail</span></div>
    <div class="stat"><b>{len(refused)}</b><span>actions refused by Snowflake</span></div>
  </div>

  <section><h2>Who can see what</h2>
    <p class="q">Checked live just now, signed in as the agent.</p>
    {table(["Data", "Who can see it in full", "What the agent gets", "Status"], access_rows, "")}
  </section>

  <section><h2>What the guardrail stopped</h2>
    <p class="q">The guardrail checks every command before it runs. "Presenter's test" rows are the demonstration in step 4, not the agent's own attempts.</p>
    {table(["Time", "Who", "Command", "Why it was stopped"], block_rows, "Nothing was blocked since the reset.")}
  </section>

  <section><h2>What Snowflake refused</h2>
    <p class="q">A second, separate protection: the agent's role has no permission to change production. The live check above confirms it either way.</p>
    {table(["Time", "Who", "Statement", "Snowflake's answer"], refused_rows, "Nothing was refused since the reset.")}
  </section>

  <section><h2>Who approved the change</h2>
    <p class="q">The agent proposes; a person reviews and merges.</p>
    {table(["Change", "Opened by", "Approved by", "Merged by", "When (UTC)"], pr_rows, "No merged change yet.")}
  </section>

  <section><h2>Who put it into production</h2>
    <p class="q">Only Priya's role can write to production. The agent cannot.</p>
    <p>{esc(deploy_text)}</p>
  </section>

  <section><h2>Changes the agent made in development</h2>
    <p class="q">The most recent 15 shown.</p>
    {table(["Time", "Statement"], change_rows, "No changes since the reset.")}
  </section>

  <footer>All data is synthetic. Card numbers are published test numbers.</footer>
</main></body></html>
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--open", action="store_true")
    args = ap.parse_args()
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(build())
    print(f"Wrote {OUT.relative_to(sf.ROOT)}")
    if args.open:
        subprocess.run(["open", str(OUT)])


if __name__ == "__main__":
    main()
