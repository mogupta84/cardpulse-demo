"""Put the demo back to its starting state, so it can be rehearsed again.

Run as the presenter, never by the agent. It:
  * drops and rebuilds CARDPULSE_PROD and CARDPULSE_DEV from the same seed
    (data, staging tables, policies, grants, fresh dev clone, empty dbt output)
  * deletes dbt's build output (dbt/target, dbt/logs)
  * clears the guardrail log (the old one is kept as guardrail.log.prev)
  * records the reset time, so the evidence page only shows this run
  * with --git: saves any uncommitted work with `git stash`, then puts the
    local main branch back on the `demo-start` tag

The MCP server and the agent's access token are not touched.

Usage:  python scripts/reset.py [--git]
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import setup  # noqa: E402
import sf  # noqa: E402

HOOK_LOG = sf.ROOT / ".claude" / "hooks" / "guardrail.log"


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(sf.ROOT), *args], check=True, capture_output=True, text=True).stdout.strip()


def reset_git() -> None:
    print("Git: back to the starting point")
    if git("status", "--porcelain"):
        git("stash", "push", "--include-untracked", "-m", f"reset.py {time.strftime('%Y-%m-%d %H:%M')}")
        print("  uncommitted work saved with git stash (see `git stash list`)")
    git("switch", "main")
    git("reset", "--hard", "demo-start")
    print("  main is at demo-start. If GitHub has a merged demo PR, push with:")
    print("  git push --force-with-lease origin main")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--git", action="store_true", help="also put local main back on the demo-start tag")
    args = ap.parse_args()

    started = time.time()
    setup.generate_data()
    with sf.connect("priya") as conn:
        print("Dropping CARDPULSE_DEV and CARDPULSE_PROD")
        with conn.cursor() as cur:
            cur.execute("DROP DATABASE IF EXISTS CARDPULSE_DEV")
            cur.execute("DROP DATABASE IF EXISTS CARDPULSE_PROD")
        setup.build_snowflake(conn, with_mcp=False)

    for build_dir in ("target", "logs"):
        path = sf.ROOT / "dbt" / build_dir
        if path.is_dir():
            shutil.rmtree(path)
    print("dbt build output cleared")

    if HOOK_LOG.exists():
        HOOK_LOG.replace(HOOK_LOG.with_suffix(".log.prev"))
        print("Guardrail log cleared")

    if args.git:
        reset_git()

    setup.mark_reset()
    print(f"\nReset done in {time.time() - started:.0f}s. Next: python scripts/preflight.py")


if __name__ == "__main__":
    main()
