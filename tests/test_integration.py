"""Integration tests against a real MariaDB server (CI: 10.11, 11.4, 11.8).

Environment: VDB_MARIADB_HOST/PORT/USER/PASSWORD/DATABASE/SSL_MODE/SSL_CA for the
least-privilege account, plus
  VDB_TEST_LINE      expected server line (10.11, 11.4, 11.8)
  VDB_TEST_TLS       1 when the server has TLS and the CA is configured
  VDB_TEST_PS        1 when performance_schema is ON
  VDB_TEST_WRITER_*  USER/PASSWORD of an account with write privileges
"""

from __future__ import annotations

import os
import sys
from typing import Any

import anyio
import pytest
from mcp import Client, StdioServerParameters

from vdb_mariadb_mcp import tools
from vdb_mariadb_mcp.config import Settings
from vdb_mariadb_mcp.db import Database, DatabaseError
from vdb_mariadb_mcp.server import build_server

pytestmark = pytest.mark.integration

LINE = os.environ.get("VDB_TEST_LINE", "")
TLS = os.environ.get("VDB_TEST_TLS") == "1"
PS = os.environ.get("VDB_TEST_PS") == "1"


@pytest.fixture(scope="module")
def db() -> Database:
    return Database(Settings.from_env())


def test_check_connection(db: Database) -> None:
    info = tools.check_connection(db)
    assert info["mariadb_line"] == LINE and info["vdb_lts_line"] == LINE
    assert info["vector_support"] is (LINE == "11.8")
    assert info["current_user"].startswith("vdb_agent@")
    assert "password" not in repr(info).lower()
    if TLS:
        assert info["tls"]["encrypted"] and info["tls"]["certificate_verified"] and info["tls"]["hostname_verified"]
        assert info["tls"]["protocol"].startswith("TLSv1.")
    else:
        assert not info["tls"]["encrypted"]
        assert any("NOT encrypted" in w for w in info["warnings"])


def test_account_privileges(db: Database) -> None:
    info = tools.check_account_privileges(db)
    assert info["level"] == "read_only"
    assert info["privileges"]["shop.*"] == ["SELECT", "SHOW VIEW"]
    assert info["tools"] == {"explain_and_schema": True, "top_queries": True, "replication_status": True}
    assert info["limits"]["max_user_connections"] == 5
    assert info["limits"]["require_ssl"] is TLS


def test_writer_account_is_flagged() -> None:
    settings = Settings.from_env(
        {
            **os.environ,
            "VDB_MARIADB_USER": os.environ["VDB_TEST_WRITER_USER"],
            "VDB_MARIADB_PASSWORD": os.environ["VDB_TEST_WRITER_PASSWORD"],
        }
    )
    info = tools.check_account_privileges(Database(settings))
    assert info["level"] == "read_write"
    assert any("Write/DDL" in i for i in info["issues"])


def test_session_is_read_only(db: Database) -> None:
    with pytest.raises(DatabaseError, match=r"1792|1142|READ ONLY"):
        db.query("INSERT INTO shop.audit_events VALUES (NOW(), 'x')")


def test_explain_query(db: Database) -> None:
    plan = tools.explain_query(db, "SELECT * FROM orders WHERE status = 'paid' ORDER BY total DESC LIMIT 5")
    assert plan["tables"][0]["table_name"] == "orders"
    assert plan["tables"][0]["access_type"] == "ALL"
    assert any("Full table scan of orders" in n for n in plan["notes"])
    assert any("filesort" in n for n in plan["notes"])
    analyzed = tools.explain_query(
        db,
        "SELECT c.city, COUNT(*) FROM customers c JOIN orders o ON o.customer_id = c.id GROUP BY c.city",
        analyze=True,
    )
    assert analyzed["analyzed"] is True
    assert any("r_rows" in t for t in analyzed["tables"])
    with pytest.raises(ValueError):
        tools.explain_query(db, "DELETE FROM orders")


def test_top_queries(db: Database) -> None:
    for _ in range(3):
        db.query("SELECT COUNT(*) AS n FROM orders WHERE status = 'paid'")
    result = tools.top_queries(db, limit=50, order_by="rows_examined", schema="shop")
    assert result["available"] is PS
    if PS:
        assert any("orders" in q["query"] for q in result["queries"])


def test_index_suggestions(db: Database) -> None:
    result = tools.index_suggestions(db, "shop")
    kinds = {(s["kind"], s["table"]) for s in result["suggestions"]}
    assert ("missing_primary_key", "audit_events") in kinds
    redundant = [s for s in result["suggestions"] if s["kind"] == "redundant_index"]
    assert [(s["index"], s["covered_by"]) for s in redundant] == [("idx_customer", "idx_customer_created")]
    assert result["usage"]["performance_schema"] is PS


def test_vector_status(db: Database) -> None:
    result = tools.vector_status(db, "shop")
    if LINE != "11.8":
        assert result["supported"] is False and "needs MariaDB 11.8" in result["message"]
        return
    assert result["supported"] is True
    columns = {(c["table_name"], c["column_name"]): c["indexed"] for c in result["vector_columns"]}
    assert columns == {("documents", "embedding"): True, ("drafts", "embedding"): False}
    assert result["vector_indexes"][0]["table_name"] == "documents"
    assert "mhnsw_default_m" in result["mhnsw_settings"]
    assert result["notes"] and "drafts.embedding" in result["notes"][0]


def test_replication_status(db: Database) -> None:
    result = tools.replication_status(db)
    assert result["replica_status_available"] is True
    assert result["role"] == "primary or standalone"
    assert result["channels"] == []


def test_mcp_stdio_end_to_end() -> None:
    env = {**os.environ, "PYTHONUNBUFFERED": "1"}
    params = StdioServerParameters(command=sys.executable, args=["-m", "vdb_mariadb_mcp"], env=env)

    async def main() -> None:
        async with Client(params) as client:
            conn: Any = (await client.call_tool("check_connection", {})).structured_content
            assert conn["mariadb_line"] == LINE
            plan = await client.call_tool(
                "explain_query", {"sql": "SELECT id FROM customers WHERE email = 'user1@example.test'"}
            )
            assert not plan.is_error
            data: Any = plan.structured_content
            assert data["tables"][0]["access_type"] == "const"
            refused = await client.call_tool("explain_query", {"sql": "DROP TABLE customers"})
            assert refused.is_error
            text = "".join(getattr(c, "text", "") for c in refused.content)
            assert os.environ["VDB_MARIADB_PASSWORD"] not in text

    anyio.run(main)


def test_mcp_in_process(db: Database) -> None:
    async def main() -> None:
        async with Client(build_server(lambda: db)) as client:
            result = await client.call_tool("index_suggestions", {"schema": "shop"})
            assert not result.is_error

    anyio.run(main)
