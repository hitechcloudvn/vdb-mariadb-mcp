<p align="center"><img src="images/banner-en.png" alt="Read-only MCP server for vDB MariaDB"></p>

# Read-only MCP server for vDB MariaDB: showcase

**English** · [Tiếng Việt](SHOWCASE.vi.md) · [Back to README](../../README.md)

Eight diagnostic tools that let an AI agent inspect vDB MariaDB without being able to change it.

Download: [PowerPoint](vdb-mariadb-mcp-en.pptx) · [PDF](vdb-mariadb-mcp-en.pdf)

## Let the agent look, not touch

| Before | With this project |
| --- | --- |
| The agent gets a full SQL console on production | Eight fixed tools, read-only sessions, a time limit and a row cap |
| "TLS is on" is taken on trust | check_connection reports whether certificate and host name were verified |
| Finding a slow query takes an expert and an hour | top_queries and explain_query point to the statement and the full scan |

## What the agent can ask

<img src="images/features-en.png" alt="Connection check; Privilege check; Top queries; EXPLAIN one SELECT; Index suggestions; Vector and replication">

## From question to answer

<img src="images/flow-en.png" alt="Agent calls a tool → Credentials → Open session → Check the SQL → Return the result">

## Inside the server

| Part | What it does |
| --- | --- |
| server.py | MCP server and tool registration |
| tools.py | The eight tools |
| sqlguard.py | Rejects anything other than one plain SELECT |
| db.py, config.py | Read-only session, TLS modes, environment and keyring |
| plans.py, versions.py | vDB plans, option ids and version features, no prices |
| tests/ | Unit, MCP protocol and integration tests |

## Connect it to Claude Code

1. Create a read-only database account for the agent
2. Store its password in the OS keyring with set-password
3. Register the server in your agent and call check_connection

```bash
BASE=https://github.com/hitechcloudvn/vdb-mariadb-mcp
REL=$BASE/releases/download/v0.1.0
WHEEL=$REL/vdb_mariadb_mcp-0.1.0-py3-none-any.whl
uvx --from "$WHEEL" vdb-mariadb-mcp set-password \
  --user <agent-user> --db-host <your-vdb-host>

claude mcp add vdb-mariadb \
  --env VDB_MARIADB_HOST=<your-vdb-host> \
  --env VDB_MARIADB_USER=<agent-user> \
  --env VDB_MARIADB_DATABASE=<app> \
  -- uvx --from "$WHEEL" vdb-mariadb-mcp
```

## Limits you should know

- **The account is the real boundary.** Always use a dedicated least-privilege account, not the admin user
- **HTTP mode has no login.** Keep it on localhost or behind a reverse proxy that authenticates
- **Some tools need privileges.** top_queries needs performance_schema, replica details need SLAVE MONITOR

## Deck preview

[<img src="images/deck-en.png" alt="Deck preview">](vdb-mariadb-mcp-en.pdf)
