"""Write the Snowflake CLI connection the agent uses: config/snowflake/config.toml.

It holds one connection, the agent's (CARDPULSE_AGENT, key pair, AGENT_ROLE),
and makes it the default, so `snow sql -q "..."` in Claude Code's terminal runs
as the agent. There is deliberately no connection for Priya here.

The file has no secrets (only the path to the agent's key) and is git-ignored
because the account name differs per presenter. Point the CLI at it with
SNOWFLAKE_HOME (set in config/demo.env). setup.py runs this for you.
"""

from __future__ import annotations

import os
import stat

import sf


def write() -> str:
    sf.load_env()
    folder = sf.ROOT / "config" / "snowflake"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "config.toml"
    path.write_text(
        'default_connection_name = "cardpulse_agent"\n\n'
        "[connections.cardpulse_agent]\n"
        f'account = "{os.environ["SNOWFLAKE_ACCOUNT"]}"\n'
        'user = "CARDPULSE_AGENT"\n'
        'authenticator = "SNOWFLAKE_JWT"\n'
        f'private_key_file = "{sf.key_dir() / "agent.p8"}"\n'
        'role = "AGENT_ROLE"\n'
        'warehouse = "CARDPULSE_WH"\n'
        'database = "CARDPULSE_DEV"\n'
        'schema = "ANALYTICS"\n'
    )
    # The CLI refuses a config file that others can read.
    path.chmod(stat.S_IRUSR | stat.S_IWUSR)
    return str(path)


if __name__ == "__main__":
    print(f"wrote {write()}")
