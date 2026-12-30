<p align="center"><img src="docs/presentation/images/banner-en.png" alt="Read-only MCP server for vDB MariaDB: Eight diagnostic tools that let an AI agent inspect vDB MariaDB without being able to change it"></p>

# Read-only MCP server for vDB MariaDB

**English** · [Tiếng Việt](README.vi.md)

An MCP server for people who want Claude Code, Codex, Cursor, VS Code or OpenCode to help with HiTechCloud vDB MariaDB. The agent can check TLS and privileges, list the most expensive queries, explain a SELECT and suggest indexes, all in read-only sessions. It is built on the official [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) and speaks stdio or streamable HTTP. Needs Python 3.11 or later.

> Independent project by HiTechCloud. Not an official product of, and not endorsed by, the MariaDB Foundation or MariaDB plc. MariaDB is a trademark of MariaDB plc / MariaDB Foundation.

**Showcase**: [features, flow, components](docs/presentation/SHOWCASE.md) · **Overview deck**: [PowerPoint](docs/presentation/vdb-mariadb-mcp-en.pptx), [PDF](docs/presentation/vdb-mariadb-mcp-en.pdf)

<p align="center"><img src="docs/presentation/images/features-en.png" alt="What the agent can ask: Connection check; Privilege check; Top queries; EXPLAIN one SELECT; Index suggestions; Vector and replication"></p>

## How it works

<p align="center"><img src="docs/presentation/images/flow-en.png" alt="Agent calls a tool → Credentials → Open session → Check the SQL → Return the result"></p>

## Tools

All tools are annotated `readOnlyHint: true`, `destructiveHint: false`.

| Tool | What it returns |
| --- | --- |
| `vdb_plans` | Plans (Starter, Standard, Performance, Enterprise: vCPU, RAM, free backup), versions 11.4 LTS (default) / 11.8 LTS / 10.11 LTS and every order option with its order-form id. **No prices**: links the [product page](https://hitechcloud.vn/vdb-mariadb/). No database needed. |
| `check_connection` | Server version, which vDB LTS line (10.11 / 11.4 / 11.8), MariaDB Vector support, TLS cipher/protocol, whether the certificate **and** host name were verified, read-only state, warnings. |
| `check_account_privileges` | `SHOW GRANTS` of the agent account classified as read-only / read-write / admin, roles, `REQUIRE SSL`, `MAX_USER_CONNECTIONS`, `MAX_STATEMENT_TIME`, which tools of this server it can use. |
| `top_queries` | Statement digests from `performance_schema` ordered by total time, average time, executions, rows examined or no-index use. |
| `explain_query` | `EXPLAIN FORMAT=JSON` (or `ANALYZE FORMAT=JSON`) of **one SELECT**, a table-by-table summary and notes (full scans, filesort, temporary tables, join buffer). Anything else is refused. |
| `index_suggestions` | Tables without primary key, redundant indexes, foreign keys without index; with `performance_schema`, unused indexes and queries without index. Suggestions only. |
| `vector_status` | On 11.8: `VECTOR` columns, `VECTOR INDEX`es, columns without index, `mhnsw_*` settings. On 10.11/11.4: explains that MariaDB Vector needs 11.8. |
| `replication_status` | `read_only`, GTID positions and, with `SLAVE MONITOR`, replica threads, lag and last errors. |

### Safety model

* Every session runs `SET SESSION TRANSACTION READ ONLY` and `max_statement_time`
  (default 15 s); results are capped (`VDB_MARIADB_MAX_ROWS`, default 100).
* `explain_query` accepts exactly one `SELECT`/`WITH … SELECT`; it rejects several statements,
  executable comments, `SELECT … INTO`, locking reads and DML/DDL. `ANALYZE` is opt-in.
* Passwords come from the environment or the OS keyring and never appear in tool output,
  error messages or logs.
* TLS defaults to `verify-full` (certificate chain **and** host name).
* Still: give the server a **dedicated least-privilege account**. The database, not this
  program, is the security boundary.

## When to use this vs. the official MariaDB AI Plugins

The official [MariaDB AI Plugins](https://github.com/mariadb/ai-plugins) (GPL-2.0) ship the
`mariadb-shell` MCP server and general MariaDB skills. This project does not fork, rename or copy
them; use both:

| Need | Use |
| --- | --- |
| Browse schemas, run ad-hoc SQL, general MariaDB help, development databases | Official `mariadb-shell` MCP (`/plugin install dev@mariadb`) |
| Which vDB plan/version/option ids to order, without prices | **vdb-mariadb-mcp** `vdb_plans` |
| Prove the connection to vDB is TLS-verified and the agent account is least-privilege | **vdb-mariadb-mcp** `check_connection`, `check_account_privileges` |
| Performance triage on production without any write path | **vdb-mariadb-mcp** `top_queries`, `explain_query`, `index_suggestions` |
| MariaDB Vector readiness on 11.8, replication health | **vdb-mariadb-mcp** `vector_status`, `replication_status` |

For one-command installation of both in Claude Code / Codex / Cursor / VS Code / OpenCode, see
[hitechcloudvn/vdb-mariadb-agent-plugins](https://github.com/hitechcloudvn/vdb-mariadb-agent-plugins).
Least-privilege accounts can be generated with
[hitechcloudvn/vdb-mariadb-agent-kit](https://github.com/hitechcloudvn/vdb-mariadb-agent-kit).

## Install

Python 3.11+. From the GitHub release (no PyPI package):

```sh
WHEEL=https://github.com/hitechcloudvn/vdb-mariadb-mcp/releases/download/v0.1.0/vdb_mariadb_mcp-0.1.0-py3-none-any.whl
uvx --from "$WHEEL" vdb-mariadb-mcp --version
# or
pipx install "$WHEEL"
```

## Configure

| Variable | Default | Meaning |
| --- | --- | --- |
| `VDB_MARIADB_HOST` | – | `<your-vdb-host>` from the customer portal |
| `VDB_MARIADB_PORT` | `3306` | |
| `VDB_MARIADB_USER` | – | dedicated agent account |
| `VDB_MARIADB_PASSWORD` | – | optional; otherwise read from the OS keyring |
| `VDB_MARIADB_DATABASE` | – | default schema |
| `VDB_MARIADB_SSL_MODE` | `verify-full` | `verify-full`, `verify-ca`, `require` (encrypted, not verified), `disable` |
| `VDB_MARIADB_SSL_CA` | system store | CA bundle for the server certificate |
| `VDB_MARIADB_STATEMENT_TIMEOUT` | `15` | seconds, applied as `max_statement_time` |
| `VDB_MARIADB_MAX_ROWS` | `100` | row cap per tool (max 1000) |

Store the password in the OS keyring instead of a config file:

```sh
vdb-mariadb-mcp set-password --user <agent-user> --db-host <your-vdb-host>
```

A suitable account (or use `vdb-agent-kit grants --role readonly --db <app>`):

```sql
CREATE USER 'vdb_agent'@'<your-ip>' IDENTIFIED BY '<strong-password>'
  REQUIRE SSL WITH MAX_USER_CONNECTIONS 5 MAX_STATEMENT_TIME 30;
GRANT SELECT, SHOW VIEW ON <app>.* TO 'vdb_agent'@'<your-ip>';
GRANT SELECT ON performance_schema.* TO 'vdb_agent'@'<your-ip>';   -- top_queries
GRANT SLAVE MONITOR ON *.* TO 'vdb_agent'@'<your-ip>';             -- replication_status
```

### Claude Code

```sh
claude mcp add vdb-mariadb \
  --env VDB_MARIADB_HOST=<your-vdb-host> --env VDB_MARIADB_USER=<agent-user> \
  --env VDB_MARIADB_DATABASE=<app> \
  -- uvx --from "$WHEEL" vdb-mariadb-mcp
```

### Cursor / VS Code (`mcp.json`)

```json
{
  "mcpServers": {
    "vdb-mariadb": {
      "command": "uvx",
      "args": ["--from", "https://github.com/hitechcloudvn/vdb-mariadb-mcp/releases/download/v0.1.0/vdb_mariadb_mcp-0.1.0-py3-none-any.whl", "vdb-mariadb-mcp"],
      "env": { "VDB_MARIADB_HOST": "<your-vdb-host>", "VDB_MARIADB_USER": "<agent-user>", "VDB_MARIADB_DATABASE": "<app>" }
    }
  }
}
```

(VS Code uses the key `servers` instead of `mcpServers`.)

### Streamable HTTP

```sh
vdb-mariadb-mcp --transport http --host 127.0.0.1 --port 8000   # endpoint http://127.0.0.1:8000/mcp
```

The HTTP endpoint has no authentication of its own: keep it on localhost or behind an
authenticating reverse proxy.

## Development

[![CI](https://github.com/hitechcloudvn/vdb-mariadb-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/hitechcloudvn/vdb-mariadb-mcp/actions/workflows/ci.yml)

```sh
pip install -e ".[dev]"
ruff check . && ruff format --check . && mypy
pytest                      # unit + MCP protocol tests (in-process, stdio, HTTP)
pytest -m integration       # needs a MariaDB server, see tests/test_integration.py
```

CI runs the integration tests on MariaDB 10.11, 11.4 and 11.8, both without TLS and with TLS
`verify-full` + `performance_schema`, and installs the built wheel to list the tools over stdio.

## Links

* vDB MariaDB: https://hitechcloud.vn/vdb-mariadb/ · customer portal: https://my.hitechcloud.vn
* Official MariaDB AI Plugins: https://github.com/mariadb/ai-plugins
* Model Context Protocol: https://modelcontextprotocol.io

## License

[Apache-2.0](LICENSE) © 2026 HiTechCloud. This project talks to MariaDB through PyMySQL and does
not include MariaDB Server or connector code.

## Project documents

[License](LICENSE) · [Notices](NOTICE) · [Security policy](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Support](SUPPORT.md) · [Changelog](CHANGELOG.md)
