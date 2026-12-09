"""Shared helpers: load config/demo.env and connect to Snowflake as a demo user."""

from __future__ import annotations

import getpass
import os
import re
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", message=".*doesn't match a supported version.*")

import snowflake.connector  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

USERS = {
    # name: (Snowflake user, role, key file name)
    "priya": ("PRIYA", "CARDPULSE_ADMIN", "priya.p8"),
    "agent": ("CARDPULSE_AGENT", "AGENT_ROLE", "agent.p8"),
}


def load_env() -> None:
    """Read config/demo.env into os.environ without overriding what is already set."""
    path = ROOT / "config" / "demo.env"
    if not path.exists():
        raise SystemExit("config/demo.env not found. Copy config/demo.env.example and fill it in.")
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = os.path.expandvars(value.strip().strip('"').strip("'"))
        os.environ.setdefault(key.strip(), value)


def key_dir() -> Path:
    return Path(os.environ.get("CARDPULSE_KEY_DIR", str(Path.home() / ".snowflake/keys/cardpulse"))).expanduser()


def priya_passphrase() -> str:
    """Priya's key passphrase: from PRIYA_KEY_PASSPHRASE in the presenter's shell, or asked for once."""
    if not os.environ.get("PRIYA_KEY_PASSPHRASE"):
        os.environ["PRIYA_KEY_PASSPHRASE"] = getpass.getpass("Passphrase for Priya's key: ")
    return os.environ["PRIYA_KEY_PASSPHRASE"]


def connect(who: str, **extra):
    load_env()
    user, role, key_file = USERS[who]
    if who == "priya":
        extra["private_key_file_pwd"] = priya_passphrase()
    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=user,
        role=role,
        authenticator="SNOWFLAKE_JWT",
        private_key_file=str(key_dir() / key_file),
        warehouse="CARDPULSE_WH",
        session_parameters={"QUERY_TAG": f"cardpulse-demo-{who}"},
        **extra,
    )


def run_file(conn, path: Path, quiet: bool = False) -> None:
    """Run every statement in a SQL file, stopping on the first error."""
    text = path.read_text()
    if not quiet:
        print(f"  running {path.relative_to(ROOT)}")
    for cur in conn.execute_string(text, remove_comments=True):
        cur.close()


def scalar(conn, sql: str):
    with conn.cursor() as cur:
        cur.execute(sql)
        row = cur.fetchone()
        return row[0] if row else None


def rows(conn, sql: str):
    with conn.cursor() as cur:
        cur.execute(sql)
        return cur.fetchall()


def try_sql(conn, sql: str) -> tuple[bool, str]:
    """Run SQL and report (succeeded, message) instead of raising."""
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
        return True, "ok"
    except snowflake.connector.errors.Error as e:
        msg = re.sub(r"\s+", " ", str(e))
        return False, msg
