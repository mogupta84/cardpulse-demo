-- Snowflake-managed MCP server for the agent. Run as CARDPULSE_ADMIN.
-- Claude Code connects to it over HTTPS with the agent's access token, so
-- every query runs as CARDPULSE_AGENT with AGENT_ROLE: production stays
-- read-only and the data stays masked, whatever SQL the agent sends.
--
-- read_only is false so the agent can build in dev. Snowflake permissions,
-- not this flag, keep production read-only.
--
-- Endpoint:
--   https://<org>-<account>.snowflakecomputing.com/api/v2/databases/CARDPULSE_GOVERNANCE/schemas/MCP/mcp-servers/CARDPULSE_AGENT_MCP
-- (use hyphens, not underscores, in the host name)

CREATE OR REPLACE MCP SERVER CARDPULSE_GOVERNANCE.MCP.CARDPULSE_AGENT_MCP
  FROM SPECIFICATION $$
tools:
  - title: "CardPulse SQL"
    name: "sql_exec"
    type: "SYSTEM_EXECUTE_SQL"
    description: "Run SQL in Snowflake as the CardPulse agent. CARDPULSE_PROD is read-only for this role; build in CARDPULSE_DEV. Always use fully qualified names (DATABASE.SCHEMA.TABLE)."
    config:
      read_only: false
      query_timeout: 120
      warehouse: "CARDPULSE_WH"
$$;

GRANT USAGE ON MCP SERVER CARDPULSE_GOVERNANCE.MCP.CARDPULSE_AGENT_MCP TO ROLE AGENT_ROLE;
