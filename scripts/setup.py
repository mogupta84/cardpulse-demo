"""Build the whole CardPulse demo in Snowflake. Run as the presenter, never by the agent.

Prerequisites: build/00_bootstrap.sql has been run in Snowsight, and
config/demo.env is filled in (see README).

Usage:
  python scripts/setup.py              # first time: everything (MCP server only if CARDPULSE_USE_MCP=1)
  python scripts/setup.py --skip-mcp   # rebuild data and policies only
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import make_snow_config  # noqa: E402
import sf  # noqa: E402

SQL = sf.ROOT / "sql"
DATA = sf.ROOT / "data" / "out"
STATE = sf.ROOT / ".demo_state"

TABLES = {
    "CUSTOMERS": "customers.csv",
    "ACCOUNTS": "accounts.csv",
    "CARDS": "cards.csv",
    "MERCHANTS": "merchants.csv",
    "TRANSACTIONS": "transactions.csv",
    "FINANCE_DAILY_CONTROL": "finance_daily_control.csv",
}


def generate_data() -> None:
    print("1. Generating synthetic data")
    subprocess.run([sys.executable, str(sf.ROOT / "data" / "generate.py"), "--out", str(DATA)], check=True)


def load_data(conn) -> None:
    print("  loading CSV files")
    with conn.cursor() as cur:
        for table, file in TABLES.items():
            path = (DATA / file).resolve()
            stage = f"@CARDPULSE_PROD.RAW.%{table}"
            cur.execute(f"PUT 'file://{path}' {stage} AUTO_COMPRESS = TRUE OVERWRITE = TRUE")
            cur.execute(
                f"COPY INTO CARDPULSE_PROD.RAW.{table} FROM {stage} "
                "FILE_FORMAT = (FORMAT_NAME = 'CARDPULSE_PROD.RAW.CSV_HEADER') PURGE = TRUE"
            )
            n = sf.scalar(conn, f"SELECT COUNT(*) FROM CARDPULSE_PROD.RAW.{table}")
            print(f"    {table:<22} {n:>7,} rows")


def build_snowflake(conn, with_mcp: bool) -> None:
    print("2. Building production database")
    sf.run_file(conn, SQL / "01_objects.sql")
    load_data(conn)
    print("3. Applying masking and row access policies")
    sf.run_file(conn, SQL / "02_governance.sql")
    print("4. Creating old staging tables")
    sf.run_file(conn, SQL / "03_staging_tables.sql")
    print("5. Granting access")
    sf.run_file(conn, SQL / "04_grants.sql")
    print("6. Cloning production into the development database")
    sf.run_file(conn, SQL / "05_dev_clone.sql")
    if with_mcp:
        print("7. Creating the agent's MCP server")
        sf.run_file(conn, SQL / "06_mcp_server.sql")


def mark_reset() -> None:
    STATE.mkdir(exist_ok=True)
    (STATE / "reset_at").write_text(datetime.now(timezone.utc).isoformat(timespec="seconds"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-mcp", action="store_true", help="do not (re)create the MCP server")
    args = ap.parse_args()

    started = time.time()
    print(f"0. Agent's Snowflake CLI connection: {make_snow_config.write()}")
    generate_data()
    with sf.connect("priya") as conn:
        build_snowflake(conn, with_mcp=os.environ.get("CARDPULSE_USE_MCP") == "1" and not args.skip_mcp)
    mark_reset()
    print(f"\nDone in {time.time() - started:.0f}s. Next: python scripts/preflight.py")


if __name__ == "__main__":
    main()
