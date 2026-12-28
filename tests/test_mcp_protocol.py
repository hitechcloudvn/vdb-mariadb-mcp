"""MCP protocol tests with the official SDK client: in-process, stdio and streamable HTTP."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from typing import Any

import anyio
from mcp import Client, StdioServerParameters

from vdb_mariadb_mcp.server import build_server

TOOLS = {
    "vdb_plans",
    "check_connection",
    "check_account_privileges",
    "top_queries",
    "explain_query",
    "index_suggestions",
    "vector_status",
    "replication_status",
}


def _clean_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("VDB_MARIADB_")}
    env["PYTHONUNBUFFERED"] = "1"
    return env


def test_in_process_tools_are_read_only() -> None:
    async def main() -> None:
        with anyio.fail_after(30):
            await check()

    async def check() -> None:
        async with Client(build_server()) as client:
            listed = await client.list_tools()
            assert {t.name for t in listed.tools} == TOOLS
            for t in listed.tools:
                assert t.annotations is not None and t.annotations.read_only_hint is True, t.name
                assert t.annotations.destructive_hint is False
                assert t.description
            plans = await client.call_tool("vdb_plans", {})
            assert not plans.is_error
            data: Any = plans.structured_content
            assert [p["plan"] for p in data["plans"]] == ["Starter", "Standard", "Performance", "Enterprise"]

            refused = await client.call_tool("explain_query", {"sql": "DELETE FROM customers"})
            assert refused.is_error
            assert "only SELECT statements are allowed" in refused.content[0].text  # type: ignore[union-attr]

    anyio.run(main)


def test_missing_configuration_is_a_tool_error(monkeypatch: Any) -> None:
    for key in list(os.environ):
        if key.startswith("VDB_MARIADB_"):
            monkeypatch.delenv(key)

    async def main() -> None:
        async with Client(build_server()) as client:
            result = await client.call_tool("check_connection", {})
            assert result.is_error
            assert "VDB_MARIADB_HOST" in result.content[0].text  # type: ignore[union-attr]

    anyio.run(main)


def test_stdio_transport() -> None:
    params = StdioServerParameters(command=sys.executable, args=["-m", "vdb_mariadb_mcp"], env=_clean_env())

    async def main() -> None:
        async with Client(params) as client:
            listed = await client.list_tools()
            assert {t.name for t in listed.tools} == TOOLS

    anyio.run(main)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_streamable_http_transport() -> None:
    port = _free_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "vdb_mariadb_mcp", "--transport", "http", "--port", str(port)],
        env=_clean_env(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    try:
        deadline = time.monotonic() + 30
        while True:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                if time.monotonic() > deadline or proc.poll() is not None:
                    raise AssertionError(
                        proc.stderr.read().decode() if proc.stderr else "server did not start"
                    ) from None
                time.sleep(0.2)

        async def main() -> None:
            async with Client(f"http://127.0.0.1:{port}/mcp") as client:
                listed = await client.list_tools()
                assert {t.name for t in listed.tools} == TOOLS
                plans = await client.call_tool("vdb_plans", {})
                assert not plans.is_error

        anyio.run(main)
    finally:
        proc.terminate()
        proc.wait(timeout=10)
