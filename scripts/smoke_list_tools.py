"""Starts the server over stdio with the official MCP client and lists its tools.

Usage: python scripts/smoke_list_tools.py COMMAND [ARGS...]
"""

from __future__ import annotations

import os
import sys

import anyio
from mcp import Client, StdioServerParameters

EXPECTED = {
    "vdb_plans",
    "check_connection",
    "check_account_privileges",
    "top_queries",
    "explain_query",
    "index_suggestions",
    "vector_status",
    "replication_status",
}


async def main(argv: list[str]) -> int:
    env = {k: v for k, v in os.environ.items() if not k.startswith("VDB_MARIADB_")}
    params = StdioServerParameters(command=argv[0], args=argv[1:], env=env)
    async with Client(params) as client:
        names = {t.name for t in (await client.list_tools()).tools}
    print("tools:", ", ".join(sorted(names)))
    missing = EXPECTED - names
    if missing:
        print("missing:", ", ".join(sorted(missing)), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    raise SystemExit(anyio.run(main, sys.argv[1:]))
