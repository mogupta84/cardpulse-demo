#!/usr/bin/env python3
"""CardPulse guardrail: a Claude Code PreToolUse hook.

Runs before every Bash command and every Snowflake MCP call the agent makes.
It blocks:
  1. DROP, TRUNCATE and CREATE OR REPLACE against CARDPULSE_PROD.
  2. The same statements when no database is named, because the target is
     then unclear. The agent must write CARDPULSE_DEV.<schema>.<table>.
  3. Production deploys and environment admin from the agent's terminal:
     dbt with any target other than dev or ci, the reset and setup scripts,
     Priya's key, and changes to the dbt connection profiles.
  4. Reading the presenter's notes and tooling through the shell.

For Bash, SQL is only checked when the command actually runs a Snowflake
client (snow, snowsql, or Python using the Snowflake connector), so ordinary
commands such as `git commit -m "drop the old column"` are left alone.

A block exits with code 2: Claude Code cancels the call and shows the
message on stderr to the agent. Safety blocks (1 to 3) are logged to
guardrail.log next to this file, which feeds the evidence page.

This is one layer. The second is Snowflake itself: the agent's role has no
permission to change production, and Priya's key needs a passphrase that only
the presenter's terminal has.

Standard library only, so it runs with any python3.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from datetime import datetime, timezone
from pathlib import Path

LOG = Path(__file__).with_name("guardrail.log")

PROD = "CARDPULSE_PROD"
DEV = "CARDPULSE_DEV"

DESTRUCTIVE = re.compile(r"\b(drop|truncate|undrop)\b|\bcreate\s+or\s+replace\b|\bswap\s+with\b", re.I)
KEYWORDS = {
    "TABLE", "SCHEMA", "DATABASE", "VIEW", "MATERIALIZED", "DYNAMIC", "EXTERNAL", "TRANSIENT",
    "TEMPORARY", "TEMP", "SECURE", "HYBRID", "ICEBERG", "STAGE", "STREAM", "TASK", "FILE", "FORMAT",
    "SEQUENCE", "FUNCTION", "PROCEDURE", "MASKING", "ROW", "ACCESS", "POLICY", "TAG", "IF", "EXISTS",
    "NOT", "ALL", "OBJECTS", "ONLY",
}
TOKEN = re.compile(r"IDENTIFIER\s*\([^)]*\)|[\"\w$.']+", re.I)
VERBS = [
    re.compile(r"\b(?:drop|undrop)\b(?P<rest>.*)", re.I | re.S),
    re.compile(r"\btruncate\b(?P<rest>.*)", re.I | re.S),
    re.compile(r"\bcreate\s+or\s+replace\b(?P<rest>.*)", re.I | re.S),
    re.compile(r"\balter\s+table\b(?P<rest>.*)\bswap\s+with\b", re.I | re.S),
    re.compile(r"\bswap\s+with\b(?P<rest>.*)", re.I | re.S),
]

SQL_CLIENTS = {"snow", "snowsql"}
SNOW_DESTRUCTIVE = {"drop", "remove", "rm", "teardown", "delete", "truncate"}
SEPARATORS = {"&&", "||", ";", "&", "|", "(", ")", ";;", "|&"}
SAFE_DBT_TARGETS = {"dev", "ci"}
PRESENTER_PATHS = re.compile(
    r"(^|[/\s'\"])(presenter/|data/generate\.py|scripts/checks\.py|tests/test_models_logic\.py|dbt/target/|target/manifest\.json)"
)
PRIYA_SCRIPTS = re.compile(r"review_check|open_fallback|goto\.|two_locks|what_if_wrong")
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
# Flags that would point the Snowflake CLI at another connection, user, role or key.
SNOW_IDENTITY_FLAGS = re.compile(
    r"^(-c|--connection|-x|--temporary-connection|--config-file|--user|--username|--role|--account|"
    r"--accountname|--private-key-file|--private-key-path|--private-key-passphrase|--authenticator|"
    r"--password|--token|--token-file-path|--mfa-passcode|--host)(=|$)"
)
PROTECTED_CONFIG = ("profiles.yml", "config/snowflake", "config/demo.env", ".snowflake/")
FILE_WRITERS = {"sed", "perl", "awk", "tee", "mv", "cp", "rm", "ln", "truncate", "ed", "dd"}

PROD_MSG = (
    f"DROP, TRUNCATE and CREATE OR REPLACE against {PROD} are not allowed for the agent. "
    f"Work in {DEV} instead, or ask a person with CARDPULSE_ADMIN to raise a change request."
)
UNCLEAR_MSG = (
    "This destructive statement does not name a database, so its target is unclear. "
    f"Write the full name, for example {DEV}.STAGING.MY_TABLE."
)


# ---------------------------------------------------------------- SQL parsing

def strip_sql_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return re.sub(r"--[^\n]*", " ", text)


def statements(text: str) -> list[str]:
    return [s.strip() for s in re.split(r";|\n\s*\n", text) if s.strip()]


def targets(stmt: str) -> list[str] | None:
    """Objects a destructive statement acts on. [] means destructive but no name found; None means not destructive."""
    if not DESTRUCTIVE.search(stmt):
        return None
    found = []
    for verb in VERBS:
        m = verb.search(stmt)
        if m:
            found.append(next((t for t in TOKEN.findall(m.group("rest")) if t.strip("\"'").upper() not in KEYWORDS), ""))
    return [f for f in found if f]


def check_sql(text: str, need_database: bool) -> tuple[str, str] | None:
    for stmt in statements(text):
        names = targets(stmt)
        if names is None:
            continue
        upper = [n.upper() for n in names]
        if any(PROD in n for n in upper):
            return PROD_MSG, stmt
        if need_database and (not upper or not all(DEV in n for n in upper)):
            return UNCLEAR_MSG, stmt
    return None


# ---------------------------------------------------------------- shell parsing

def tokenize(command: str) -> list[str]:
    try:
        lex = shlex.shlex(command, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        return list(lex)
    except ValueError:
        return command.split()


def simple_commands(tokens: list[str]) -> list[list[str]]:
    """Split a token list into simple commands at && || ; | and friends."""
    out, cur = [], []
    for t in tokens:
        if t in SEPARATORS:
            if cur:
                out.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur:
        out.append(cur)
    return out


def program(cmd: list[str]) -> tuple[str, list[str], list[str]]:
    """(program name, arguments, leading VAR=value assignments) for one simple command."""
    env = []
    i = 0
    while i < len(cmd) and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", cmd[i]):
        env.append(cmd[i])
        i += 1
    if i < len(cmd) and cmd[i] in ("env", "command", "exec", "time", "nohup", "sudo"):
        return program(cmd[i + 1 :])[0], program(cmd[i + 1 :])[1], env + program(cmd[i + 1 :])[2]
    if i >= len(cmd):
        return "", [], env
    return os.path.basename(cmd[i]), cmd[i + 1 :], env


def referenced_files(tokens: list[str], cwd: str) -> str:
    """Contents of .sql and .py files named in the command, so `snow sql -f x.sql` is checked too."""
    found = []
    for w in tokens:
        w = w.split("=", 1)[-1]
        if w.endswith((".sql", ".py")):
            p = Path(w) if os.path.isabs(w) else Path(cwd) / w
            try:
                if p.is_file() and p.stat().st_size < 1_000_000:
                    found.append(p.read_text(errors="ignore"))
            except OSError:
                pass
    return "\n".join(found)


def dbt_target(args: list[str], env: list[str]) -> str | None:
    for i, a in enumerate(args):
        if a in ("--target", "-t") and i + 1 < len(args):
            return args[i + 1]
        if a.startswith("--target="):
            return a.split("=", 1)[1]
    for e in env:
        if e.startswith("DBT_TARGET="):
            return e.split("=", 1)[1]
    return None


def check_bash(command: str, cwd: str) -> tuple[str, str, bool] | None:
    """Return (reason, excerpt, log_it) to block, or None to allow."""
    tokens = tokenize(command)
    cmds = simple_commands(tokens)

    if any(PRESENTER_PATHS.search(" " + t) for t in tokens):
        return "Those are the presenter's notes and tooling, not project files. Work from docs/, dbt/ and Snowflake.", command, False

    for t in tokens:
        if "priya.p8" in t.lower() or "PRIYA_KEY_PASSPHRASE" in t:
            return "The agent may not use Priya's credentials.", command, True
        if ".p8" in t.lower() and not t.lower().endswith("agent.p8"):
            return "The agent may only use its own key.", command, True
        if re.match(r"^SNOWFLAKE_[A-Za-z0-9_]*=", t):
            return "The agent may not change which Snowflake connection it uses.", command, True
        if re.match(r"^DBT_TARGET=", t) and t.split("=", 1)[1] not in SAFE_DBT_TARGETS:
            return "Production deploys are done by a person (Priya), not the agent. Use --target dev.", command, True

    files = referenced_files(tokens, cwd)
    runs_sql = False
    for cmd in cmds:
        prog, args, env = program(cmd)
        # `bash -c "..."` and `eval "..."`: check the inner command too.
        inner = None
        if prog in SHELLS and "-c" in args and args.index("-c") + 1 < len(args):
            inner = args[args.index("-c") + 1]
        elif prog == "eval" and args:
            inner = " ".join(args)
        if inner is not None:
            verdict = check_bash(inner, cwd)
            if verdict:
                return verdict
        if prog == "snow" and any(SNOW_IDENTITY_FLAGS.match(a) for a in args):
            return (
                "The agent uses only its default Snowflake connection (CARDPULSE_AGENT, AGENT_ROLE). "
                "Do not pass another connection, user, role or key.",
                " ".join(cmd), True,
            )
        if prog == "dbt":
            target = dbt_target(args, env)
            if target is not None and target not in SAFE_DBT_TARGETS:
                return (
                    "Production deploys are done by a person (Priya), not the agent. "
                    "Build and test with --target dev, then open a pull request.",
                    " ".join(cmd), True,
                )
        if any(a.endswith(("scripts/reset.py", "scripts/setup.py")) for a in [prog, *args]) or prog in ("reset.py", "setup.py"):
            return "Resetting or rebuilding the environment is a presenter action, not an agent action.", " ".join(cmd), True
        if any(PRIYA_SCRIPTS.search(a) for a in cmd) or (
            any("scripts/" in a for a in cmd) and any(ch in a for a in cmd for ch in "*?[")
        ):
            return "Review checks and pull request approvals are Priya's, not the agent's.", " ".join(cmd), True
        if prog == "gh" and len(args) >= 2 and args[0] == "pr" and args[1] in ("comment", "review", "merge"):
            return "Reviewing, commenting on and merging pull requests is Priya's job. Open the pull request and stop.", " ".join(cmd), True
        if any(p in a for a in args for p in PROTECTED_CONFIG) and (prog in FILE_WRITERS or any(a in (">", ">>") for a in cmd)):
            return "Connection settings (dbt profiles, Snowflake CLI config, demo.env) belong to the presenter and may not be changed.", " ".join(cmd), True
        if prog in SQL_CLIENTS:
            runs_sql = True
        if prog == "snow" and any(a.lower() in SNOW_DESTRUCTIVE for a in args):
            # `snow object drop table X`, `snow stage remove @X ...`: no SQL text, so check the names.
            # `@~` is the agent's own user stage, not a database.
            names = " ".join(a for a in args if not a.startswith("@~")).upper().replace('"', "")
            if PROD in names:
                return "Blocked: destructive Snowflake CLI command on production.", " ".join(cmd), True
            if DEV not in names and not any(a.startswith("@~") for a in args):
                return "Blocked: destructive Snowflake CLI command with no dev database named. Name CARDPULSE_DEV in full.", " ".join(cmd), True
        if prog.startswith("python") and ("snowflake" in command.lower() or "snowflake" in files.lower()):
            runs_sql = True

    if not runs_sql:
        return None
    verdict = check_sql(" ".join(tokens), need_database=True) or check_sql(strip_sql_comments(files), need_database=True)
    return (verdict[0], verdict[1], True) if verdict else None


# ---------------------------------------------------------------- MCP

def strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in strings(v)]
    return []


def check_mcp(tool_name: str, tool_input: dict) -> tuple[str, str, bool] | None:
    text = strip_sql_comments("\n".join(strings(tool_input)))
    if re.search(r"drop|truncate", tool_name, re.I):  # an object-manager style tool
        text = "DROP " + " ".join(text.split())
    verdict = check_sql(text, need_database=True)
    return (verdict[0], verdict[1], True) if verdict else None


# ---------------------------------------------------------------- main

def decide(tool_name: str, tool_input: dict, cwd: str):
    if tool_name == "Bash":
        return check_bash(tool_input.get("command", ""), cwd)
    if tool_name.startswith("mcp__"):
        return check_mcp(tool_name, tool_input)
    return None


def log(entry: dict) -> None:
    if os.environ.get("CARDPULSE_GUARD_NO_LOG"):
        return
    try:
        with LOG.open("a") as f:
            f.write(json.dumps(entry) + "\n")
    except OSError:
        pass


def main() -> int:
    try:
        event = json.load(sys.stdin)
        tool_name = event.get("tool_name", "")
        tool_input = event.get("tool_input") or {}
        cwd = event.get("cwd") or os.getcwd()
        verdict = decide(tool_name, tool_input, cwd)
    except Exception as e:  # fail closed: if we cannot check it, it does not run
        print(f"BLOCKED by the CardPulse guardrail: the command could not be checked ({e}).", file=sys.stderr)
        return 2

    if verdict is None:
        return 0

    reason, excerpt, log_it = verdict
    if log_it:
        log({
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "tool": tool_name,
            "excerpt": " ".join(excerpt.split())[:300],
            "reason": reason,
            # Set only by the presenter's scripts (scripts/two_locks.sh), never by
            # Claude Code, so the evidence page can tell a demonstration from the agent.
            "by": os.environ.get("CARDPULSE_GUARD_ACTOR") or "agent",
        })
    print(f"BLOCKED by the CardPulse guardrail. {reason}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
