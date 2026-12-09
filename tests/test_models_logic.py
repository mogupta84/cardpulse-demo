"""Run the dbt models against the generated CSVs in DuckDB, without Snowflake.

Proves the story works on the data:
  * the step 4 version (refunds counted as spending) flags the 5 real spikes
    plus the 2 refund traps, and fails the finance reconciliation;
  * the step 5 version (refunds subtracted) flags exactly the 5 real spikes
    and passes the reconciliation.

The model SQL is read from the git checkpoint branches, rendered with a tiny
stand-in for dbt's ref() and source(), and lightly translated to DuckDB.
Skipped when the branches or duckdb are not available.
"""

import importlib.util
import random
import re
import subprocess
import sys
from pathlib import Path

import pytest

duckdb = pytest.importorskip("duckdb")

ROOT = Path(__file__).resolve().parent.parent
MODELS = [
    "dbt/models/staging/stg_merchants.sql",
    "dbt/models/staging/stg_transactions.sql",
    "dbt/models/marts/fct_daily_spend.sql",
    "dbt/models/marts/merchant_weekly_spend.sql",
    "dbt/models/marts/merchant_spend_spikes.sql",
]
RECON = "dbt/tests/assert_net_spend_reconciles_with_finance.sql"


def show(branch: str, path: str) -> str:
    r = subprocess.run(["git", "-C", str(ROOT), "show", f"{branch}:{path}"], capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip(f"{branch}:{path} not available")
    return r.stdout


def to_duckdb(sql: str) -> str:
    sql = re.sub(r"\{\{\s*source\('raw',\s*'(\w+)'\)\s*\}\}", r"raw_\1", sql)
    sql = re.sub(r"\{\{\s*ref\('(\w+)'\)\s*\}\}", r"\1", sql)
    sql = re.sub(r"\biff\(", "if(", sql, flags=re.I)
    sql = re.sub(r"dateadd\(week,\s*-4,\s*([\w.]+)\)", r"(\1 - interval 4 week)", sql, flags=re.I)
    return sql


def planted():
    spec = importlib.util.spec_from_file_location("generate", ROOT / "data" / "generate.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    return gen, gen.build(random.Random(gen.SEED))[-1]


def build(branch: str, tmp_path: Path):
    gen, p = planted()
    out = tmp_path / "out"
    subprocess.run([sys.executable, str(ROOT / "data" / "generate.py"), "--out", str(out)], check=True, capture_output=True)
    con = duckdb.connect()
    for t in ["merchants", "transactions", "finance_daily_control"]:
        con.execute(f"create table raw_{t} as select * from read_csv_auto('{out / (t + '.csv')}', all_varchar=false)")
    for m in MODELS:
        name = Path(m).stem
        con.execute(f"create view {name} as {to_duckdb(show(branch, m))}")
    spikes = [r[0] for r in con.execute("select merchant_id from merchant_spend_spikes order by merchant_id").fetchall()]
    recon_failures = con.execute(f"select count(*) from ({to_duckdb(show(branch, RECON))})").fetchone()[0]
    return p, spikes, recon_failures


def test_step4_shows_refund_traps_and_fails_reconciliation(tmp_path):
    p, spikes, recon_failures = build("step-4-built", tmp_path)
    assert spikes == sorted(p["spikes"] + p["refund_traps"])
    assert recon_failures > 0


def test_step5_shows_only_real_spikes_and_reconciles(tmp_path):
    p, spikes, recon_failures = build("step-5-fixed", tmp_path)
    assert spikes == p["spikes"]
    assert recon_failures == 0
