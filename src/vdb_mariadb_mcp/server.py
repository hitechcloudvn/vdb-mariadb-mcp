"""MCP server wiring and command line."""

from __future__ import annotations

import argparse
import getpass
import sys
from collections.abc import Callable, Sequence
from typing import Annotated, Any, Literal, TypeVar

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from . import __version__, tools
from .config import KEYRING_SERVICE, ConfigError, Settings, keyring_service_user
from .db import Database, DatabaseError
from .plans import plans_document
from .sqlguard import NotSelectError, ensure_select

INSTRUCTIONS = """\
Read-only tools for HiTechCloud vDB MariaDB (managed MariaDB 11.8 LTS / 11.4 LTS / 10.11 LTS).
Use vdb_plans to recommend a plan (no prices: link the product page), check_connection and
check_account_privileges before anything else, then top_queries, explain_query (SELECT only),
index_suggestions, vector_status and replication_status to diagnose. Nothing here writes to the
database. For general SQL work (browsing data, running migrations in a sandbox) use the official
MariaDB AI Plugins (mariadb-shell MCP) with a least-privilege account."""

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
READ_ONLY_DB = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=True)

T = TypeVar("T")


def _guarded(fn: Callable[[], T]) -> T:
    """Turns expected failures into tool errors with safe messages."""
    try:
        return fn()
    except (ConfigError, DatabaseError, NotSelectError, ValueError) as exc:
        raise ToolError(str(exc)) from None


def build_server(database: Callable[[], Database] | None = None) -> MCPServer:
    """Creates the MCP server. ``database`` is called per tool call (default: from env)."""

    def db() -> Database:
        return database() if database else Database(Settings.from_env())

    server = MCPServer(
        "vdb-mariadb-mcp",
        title="HiTechCloud vDB MariaDB",
        version=__version__,
        instructions=INSTRUCTIONS,
        website_url="https://github.com/hitechcloudvn/vdb-mariadb-mcp",
    )

    @server.tool(annotations=READ_ONLY)
    def vdb_plans() -> dict[str, Any]:
        """vDB MariaDB plans (vCPU, RAM, free backup), versions and order options with their
        order-form ids. Prices are not included: link the product page."""
        return plans_document()

    @server.tool(annotations=READ_ONLY_DB)
    def check_connection() -> dict[str, Any]:
        """Connect with the configured account and report server version, LTS line (10.11/11.4/11.8),
        MariaDB Vector support, TLS cipher and whether the certificate and host name are verified."""
        return _guarded(lambda: tools.check_connection(db()))

    @server.tool(annotations=READ_ONLY_DB)
    def check_account_privileges() -> dict[str, Any]:
        """Audit the privileges of the configured account (read-only / read-write / admin), REQUIRE SSL
        and connection limits, and which tools of this server it can use."""
        return _guarded(lambda: tools.check_account_privileges(db()))

    @server.tool(annotations=READ_ONLY_DB)
    def top_queries(
        limit: Annotated[int, Field(ge=1, le=100, description="Number of statements")] = 10,
        order_by: Annotated[
            Literal["total_time", "avg_time", "executions", "rows_examined", "no_index"],
            Field(description="Sort key"),
        ] = "total_time",
        schema: Annotated[str | None, Field(description="Only statements run in this schema")] = None,
    ) -> dict[str, Any]:
        """Most expensive statement digests from performance_schema (time, executions, rows examined
        vs sent, queries without index, temporary disk tables)."""
        return _guarded(lambda: tools.top_queries(db(), limit, order_by, schema))

    @server.tool(annotations=READ_ONLY_DB)
    def explain_query(
        sql: Annotated[str, Field(description="One SELECT statement")],
        analyze: Annotated[
            bool, Field(description="Run ANALYZE FORMAT=JSON (executes the SELECT, read-only, with a timeout)")
        ] = False,
    ) -> dict[str, Any]:
        """EXPLAIN FORMAT=JSON (or ANALYZE) of a single SELECT, with a table-by-table summary and notes
        about full scans, filesort, temporary tables and join buffers. Anything but SELECT is refused."""
        # Validate before touching configuration or the network.
        statement = _guarded(lambda: ensure_select(sql))
        return _guarded(lambda: tools.explain_query(db(), statement, analyze))

    @server.tool(annotations=READ_ONLY_DB)
    def index_suggestions(
        schema: Annotated[str | None, Field(description="Schema (default: the configured database)")] = None,
    ) -> dict[str, Any]:
        """Tables without primary key, redundant indexes, foreign keys without index and (with
        performance_schema) unused indexes and queries that use no index. Suggestions only."""
        return _guarded(lambda: tools.index_suggestions(db(), schema))

    @server.tool(annotations=READ_ONLY_DB)
    def vector_status(
        schema: Annotated[str | None, Field(description="Schema (default: all user schemas)")] = None,
    ) -> dict[str, Any]:
        """MariaDB Vector status: support (11.8), VECTOR columns, VECTOR indexes and mhnsw settings."""
        return _guarded(lambda: tools.vector_status(db(), schema))

    @server.tool(annotations=READ_ONLY_DB)
    def replication_status() -> dict[str, Any]:
        """Replication role and health: read_only, GTID positions and, with SLAVE MONITOR, replica
        threads, lag and last errors."""
        return _guarded(lambda: tools.replication_status(db()))

    return server


def _set_password(user: str | None, host: str | None) -> int:
    try:
        import keyring
    except ImportError:
        sys.stderr.write("keyring is not installed: pip install 'vdb-mariadb-mcp[keyring]'\n")
        return 2
    user = user or input("vDB user: ").strip()
    host = host or input("vDB host: ").strip()
    password = getpass.getpass(f"Password for {user}@{host}: ")
    if not password:
        sys.stderr.write("empty password, nothing stored\n")
        return 2
    keyring.set_password(KEYRING_SERVICE, keyring_service_user(user, host), password)
    sys.stdout.write(f"Stored in the OS keyring (service {KEYRING_SERVICE!r}, account {user}@{host}).\n")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vdb-mariadb-mcp", description="HiTechCloud MCP server for vDB MariaDB")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--transport", choices=["stdio", "http"], default="stdio", help="stdio (default) or streamable HTTP"
    )
    parser.add_argument("--host", default="127.0.0.1", help="HTTP bind address (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="HTTP port (default 8000)")
    parser.add_argument("--path", default="/mcp", help="HTTP endpoint path (default /mcp)")
    sub = parser.add_subparsers(dest="command")
    pw = sub.add_parser("set-password", help="store the database password in the OS keyring")
    pw.add_argument("--user", dest="db_user", help="database user")
    pw.add_argument("--db-host", dest="db_host", help="database host")
    args = parser.parse_args(argv)
    if args.command == "set-password":
        return _set_password(args.db_user, args.db_host)
    server = build_server()
    if args.transport == "http":
        if args.host not in ("127.0.0.1", "localhost", "::1"):
            sys.stderr.write(
                "warning: the HTTP endpoint has no authentication; expose it only behind an authenticating proxy\n"
            )
        server.run("streamable-http", host=args.host, port=args.port, streamable_http_path=args.path)
    else:
        server.run("stdio")
    return 0
