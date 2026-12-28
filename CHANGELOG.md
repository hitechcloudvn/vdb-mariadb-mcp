# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-29

### Added

- MCP server (official `mcp` Python SDK) over stdio and streamable HTTP.
- Read-only tools: `vdb_plans`, `check_connection`, `check_account_privileges`,
  `top_queries`, `explain_query`, `index_suggestions`, `vector_status`, `replication_status`.
- `vdb_plans` lists MariaDB 11.8 LTS, 11.4 LTS and 10.11 LTS with their order-form ids; no prices.
- Credentials from `VDB_MARIADB_*` environment variables or the OS keyring
  (`vdb-mariadb-mcp set-password`); passwords never appear in tool output.
- `explain_query` accepts a single SELECT only; sessions run `SET SESSION TRANSACTION READ ONLY`
  with `max_statement_time`.
- Tests: unit, MCP protocol (in-process, stdio, HTTP) and integration on MariaDB 10.11, 11.4 and 11.8,
  with and without TLS.

[0.1.0]: https://github.com/hitechcloudvn/vdb-mariadb-mcp/releases/tag/v0.1.0
