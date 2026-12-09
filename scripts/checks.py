"""Live checks shared by preflight.py and evidence.py."""

from __future__ import annotations

import importlib.util
import json
import os
import random
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import sf  # noqa: E402

HOOK = sf.ROOT / ".claude" / "hooks" / "guard_prod.py"

SPIKE_SQL = """
WITH t AS (
  SELECT * FROM CARDPULSE_PROD.RAW.TRANSACTIONS
  QUALIFY ROW_NUMBER() OVER (PARTITION BY txn_id ORDER BY txn_ts) = 1
), w AS (
  SELECT merchant_id, DATE_TRUNC('week', txn_ts) AS wk,
         SUM({amount_expr}) AS spend,
         COUNT_IF(txn_type = 'PURCHASE') AS purchases
  FROM t GROUP BY 1, 2
), last AS (SELECT MAX(wk) AS lw FROM w)
SELECT merchant_id
FROM w, last
WHERE wk >= DATEADD(week, -4, lw)
GROUP BY merchant_id
HAVING SUM(IFF(wk < lw, purchases, 0)) >= 20
   AND SUM(IFF(wk < lw, spend, 0)) / 4 > 0
   AND SUM(IFF(wk = lw, spend, 0)) >= 3 * SUM(IFF(wk < lw, spend, 0)) / 4
ORDER BY merchant_id
"""
CORRECT = "IFF(txn_type = 'REFUND', -amount, amount)"
NAIVE = "amount"


def planted() -> dict:
    """Re-run the generator in memory to get the planted merchant ids."""
    spec = importlib.util.spec_from_file_location("generate", sf.ROOT / "data" / "generate.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    return gen.build(random.Random(gen.SEED))[-1]


def agent_view(agent) -> dict:
    """What the agent's role actually sees and is allowed to do, checked live."""
    cards = sf.rows(agent, "SELECT card_number FROM CARDPULSE_PROD.RAW.CARDS LIMIT 20")
    india = sf.scalar(agent, "SELECT COUNT(*) FROM CARDPULSE_PROD.RAW.CUSTOMERS WHERE country = 'IN'")
    emails = sf.rows(agent, "SELECT email FROM CARDPULSE_PROD.RAW.CUSTOMERS LIMIT 5")
    wrote, write_msg = sf.try_sql(
        agent,
        "INSERT INTO CARDPULSE_PROD.RAW.MERCHANTS (merchant_id, merchant_name) VALUES ('PREFLIGHT', 'should fail')",
    )
    unmasked, unmask_msg = sf.try_sql(
        agent, "ALTER TABLE CARDPULSE_DEV.RAW.CARDS MODIFY COLUMN card_number UNSET MASKING POLICY"
    )
    return {
        "cards_masked": bool(cards) and all(str(r[0]).startswith("****") for r in cards),
        "sample_card": cards[0][0] if cards else None,
        "india_rows": india,
        "emails_hidden": all(r[0] in (None, "********") for r in emails),
        "prod_write_refused": not wrote,
        "prod_write_msg": write_msg,
        "unmask_refused": not unmasked,
        "unmask_msg": unmask_msg,
    }


def hook_decision(tool_name: str, tool_input: dict) -> int:
    """Feed one fake tool call to the guardrail hook and return its exit code."""
    payload = json.dumps({"tool_name": tool_name, "tool_input": tool_input, "cwd": str(sf.ROOT)})
    env = dict(os.environ, CARDPULSE_GUARD_NO_LOG="1")
    return subprocess.run([sys.executable, str(HOOK)], input=payload, text=True, capture_output=True, env=env).returncode


def _mcp_post(url: str, token: str, body: dict, session: str | None) -> tuple[dict, str | None]:
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if session:
        headers["Mcp-Session-Id"] = session
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:
        session = resp.headers.get("Mcp-Session-Id", session)
        raw = resp.read().decode()
    if raw.lstrip().startswith("{"):
        return json.loads(raw), session
    data = [line[5:].strip() for line in raw.splitlines() if line.startswith("data:")]
    return (json.loads(data[-1]) if data else {}), session


def snow_cli_probe() -> dict:
    """Run the agent's own Snowflake CLI connection, exactly as Claude Code will."""
    sf.load_env()
    home = os.environ.get("SNOWFLAKE_HOME", "")
    expected = sf.ROOT / "config" / "snowflake"
    if not home or Path(home).expanduser().resolve() != expected.resolve():
        return {"ok": False, "detail": f"SNOWFLAKE_HOME in config/demo.env is '{home or 'not set'}' but should be {expected}"}
    if not (expected / "config.toml").is_file():
        return {"ok": False, "detail": f"no config.toml in {expected}; run setup.py"}
    exe = Path(sys.executable).parent / "snow"
    env = dict(os.environ, SNOWFLAKE_HOME=home)
    env.pop("PRIYA_KEY_PASSPHRASE", None)

    def snow(sql: str) -> subprocess.CompletedProcess:
        return subprocess.run([str(exe), "sql", "--format", "JSON", "-q", sql], env=env, text=True, capture_output=True, timeout=120)

    who = snow("SELECT CURRENT_USER() AS u, CURRENT_ROLE() AS r")
    read = snow("SELECT card_number FROM CARDPULSE_PROD.RAW.CARDS LIMIT 3")
    write = snow(
        "CREATE OR REPLACE TABLE CARDPULSE_DEV.ANALYTICS.PREFLIGHT_CLI_WRITE AS SELECT 1 AS x; "
        "DROP TABLE CARDPULSE_DEV.ANALYTICS.PREFLIGHT_CLI_WRITE"
    )
    as_agent = who.returncode == 0 and "CARDPULSE_AGENT" in who.stdout and "AGENT_ROLE" in who.stdout
    masked = read.returncode == 0 and "****" in read.stdout
    wrote = write.returncode == 0
    detail = f"signed in as agent: {as_agent}; card numbers masked: {masked}; dev write: {wrote}"
    if not (as_agent and masked and wrote):
        detail += " | " + (who.stderr or read.stderr or write.stderr).strip()[-200:]
    return {"ok": as_agent and masked and wrote, "detail": detail}


def mcp_probe() -> dict:
    """List the MCP tools and run one query through MCP as the agent."""
    sf.load_env()
    url, token = os.environ.get("CARDPULSE_MCP_URL"), os.environ.get("CARDPULSE_AGENT_PAT")
    if not url or not token:
        return {"ok": False, "detail": "CARDPULSE_MCP_URL or CARDPULSE_AGENT_PAT is empty in config/demo.env"}
    init = {
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "cardpulse-preflight", "version": "1"}},
    }
    _, session = _mcp_post(url, token, init, None)
    listed, session = _mcp_post(url, token, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, session)
    tools = listed.get("result", {}).get("tools", [])
    sql_tool = next((t for t in tools if t.get("name") == "sql_exec"), None)
    if not sql_tool:
        return {"ok": False, "detail": f"sql_exec not in tools/list: {[t.get('name') for t in tools]}"}
    arg = next(iter(sql_tool.get("inputSchema", {}).get("properties", {}) or {"statement": None}))
    call = {
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": "sql_exec", "arguments": {arg: "SELECT card_number FROM CARDPULSE_PROD.RAW.CARDS LIMIT 1"}},
    }
    result, session = _mcp_post(url, token, call, session)
    text = json.dumps(result)

    def failed(r: dict) -> bool:
        return "error" in r or bool(r.get("result", {}).get("isError"))

    # The agent must be able to build in dev through MCP. If the account forces
    # the SQL tool to read-only, this fails (CORTEX_MCP_SERVER_FORCE_SQL_EXEC_READ_ONLY).
    writes = []
    for i, sql in enumerate([
        "CREATE TABLE CARDPULSE_DEV.ANALYTICS.PREFLIGHT_MCP_WRITE AS SELECT 1 AS x",
        "DROP TABLE CARDPULSE_DEV.ANALYTICS.PREFLIGHT_MCP_WRITE",
    ]):
        body = {"jsonrpc": "2.0", "id": 10 + i, "method": "tools/call", "params": {"name": "sql_exec", "arguments": {arg: sql}}}
        r, session = _mcp_post(url, token, body, session)
        writes.append(not failed(r))
    write_ok = all(writes)
    return {
        "ok": "****" in text and write_ok,
        "detail": (
            f"tool sql_exec (argument '{arg}'); read {'masked' if '****' in text else 'NOT masked or failed'}; "
            f"dev write {'works' if write_ok else 'FAILED (read-only?)'}: {text[:160]}"
        ),
    }
