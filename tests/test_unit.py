from __future__ import annotations

import datetime as dt
import sys
import types
from decimal import Decimal
from typing import Any

import pytest

from vdb_mariadb_mcp import tools
from vdb_mariadb_mcp.config import ConfigError, Settings
from vdb_mariadb_mcp.db import ssl_options
from vdb_mariadb_mcp.plans import OPTION_IDS, OPTION_VALUES, PLANS, plans_document
from vdb_mariadb_mcp.sqlguard import NotSelectError, ensure_select
from vdb_mariadb_mcp.versions import parse_version


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1",
        "  select * from t where a = 'x; DROP TABLE t' ;",
        "WITH c AS (SELECT id FROM t) SELECT * FROM c",
        "(SELECT 1) UNION (SELECT 2)",
        "SELECT * FROM t -- comment; with semicolon\n WHERE id = 1",
        "SELECT `update` FROM t",
    ],
)
def test_select_accepted(sql: str) -> None:
    assert not ensure_select(sql).endswith(";")


@pytest.mark.parametrize(
    ("sql", "reason"),
    [
        ("DELETE FROM t", "only SELECT"),
        ("UPDATE t SET a = 1", "only SELECT"),
        ("SELECT 1; DROP TABLE t", "one statement"),
        ("SELECT * INTO OUTFILE '/tmp/x' FROM t", "INTO"),
        ("SELECT * FROM t FOR UPDATE", "locking"),
        ("SELECT 1 /*!50000 ; DROP TABLE t */", "executable"),
        ("WITH c AS (SELECT 1) DELETE FROM t", "WITH must"),
        ("", "empty"),
        ("SHOW GRANTS", "only SELECT"),
    ],
)
def test_non_select_refused(sql: str, reason: str) -> None:
    with pytest.raises(NotSelectError, match=reason):
        ensure_select(sql)


def test_versions() -> None:
    v = parse_version("11.8.5-MariaDB-ubu2404")
    assert (v.line, v.lts_line, v.supports_vector) == ("11.8", "11.8", True)
    v = parse_version("10.11.15-MariaDB-log")
    assert (v.lts_line, v.supports_vector) == ("10.11", False)
    assert parse_version("11.6.2-MariaDB").lts_line is None
    assert parse_version("8.0.40").supports_vector is False
    with pytest.raises(ValueError):
        parse_version("unknown")


def test_plans_document_has_ids_and_no_prices() -> None:
    doc = plans_document()
    assert [p["product_id"] for p in doc["plans"]] == [3581, 3582, 3583, 3584]
    for plan in doc["plans"]:
        versions = plan["options"]["db_engine_version"]["values"]
        assert [v["label"] for v in versions] == ["MariaDB 11.4 LTS", "MariaDB 11.8 LTS", "MariaDB 10.11 LTS"]
        assert all(isinstance(v["item_id"], int) for v in versions)
    assert {p["product_id"]: p["options"]["db_engine_version"]["values"][1]["item_id"] for p in doc["plans"]} == {
        3581: 41347,
        3582: 41348,
        3583: 41349,
        3584: 41350,
    }
    text = repr(doc).lower()
    assert "vnd" not in text and "price" in text  # only the pointer to the product page
    assert "11.8 LTS, 11.4 LTS and 10.11 LTS" in doc["versions"]


def test_option_tables_are_consistent() -> None:
    assert set(OPTION_IDS) == {p["product_id"] for p in PLANS}
    all_ids: list[int] = []
    for options in OPTION_IDS.values():
        assert set(options) == set(OPTION_VALUES)
        for name, (category, items) in options.items():
            assert len(items) == len(OPTION_VALUES[name])
            all_ids.extend([category, *items])
    assert len(all_ids) == len(set(all_ids)), "ids must be unique"


def test_settings_from_env() -> None:
    s = Settings.from_env(
        {"VDB_MARIADB_HOST": "db.example.test", "VDB_MARIADB_USER": "agent", "VDB_MARIADB_PASSWORD": "pw-from-env"}
    )
    assert (s.port, s.ssl_mode, s.max_rows) == (3306, "verify-full", 100)
    assert "pw-from-env" not in repr(s) and "pw-from-env" not in str(s.describe())
    with pytest.raises(ConfigError, match="VDB_MARIADB_HOST"):
        Settings.from_env({})
    with pytest.raises(ConfigError, match="SSL_MODE"):
        Settings.from_env(
            {
                "VDB_MARIADB_HOST": "h",
                "VDB_MARIADB_USER": "u",
                "VDB_MARIADB_PASSWORD": "p",
                "VDB_MARIADB_SSL_MODE": "off",
            }
        )


def test_password_from_keyring(monkeypatch: pytest.MonkeyPatch) -> None:
    store = {("vdb-mariadb-mcp", "agent@db.example.test"): "pw-from-keyring"}
    fake = types.ModuleType("keyring")
    fake.get_password = lambda service, user: store.get((service, user))  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "keyring", fake)
    s = Settings.from_env({"VDB_MARIADB_HOST": "db.example.test", "VDB_MARIADB_USER": "agent"})
    assert s.password == "pw-from-keyring"
    with pytest.raises(ConfigError, match="set-password"):
        Settings.from_env({"VDB_MARIADB_HOST": "other.example.test", "VDB_MARIADB_USER": "agent"})


def test_ssl_options() -> None:
    base = {"VDB_MARIADB_HOST": "h", "VDB_MARIADB_USER": "u", "VDB_MARIADB_PASSWORD": "p"}
    assert ssl_options(Settings.from_env({**base, "VDB_MARIADB_SSL_MODE": "disable"})) is None
    assert ssl_options(Settings.from_env({**base, "VDB_MARIADB_SSL_MODE": "require"})) == {
        "check_hostname": False,
        "verify_mode": "none",
    }
    ctx = ssl_options(Settings.from_env(base))
    assert getattr(ctx, "check_hostname", None) is True


def test_parse_and_classify_grants() -> None:
    targets, roles = tools.parse_grants(
        [
            "GRANT USAGE ON *.* TO `agent`@`%` IDENTIFIED BY PASSWORD '*ABCDEF'",
            "GRANT SELECT, SHOW VIEW ON `shop`.* TO `agent`@`%`",
            "GRANT SELECT (`id`, `email`), INSERT ON `shop`.`customers` TO `agent`@`%`",
            "GRANT `analyst` TO `agent`@`%`",
        ]
    )
    assert targets == {"shop.*": {"SELECT", "SHOW VIEW"}, "shop.customers": {"SELECT", "INSERT"}}
    assert roles == ["analyst"]
    result = tools.classify_privileges(targets)
    assert result["level"] == "read_write"
    assert result["tools"]["top_queries"] is False
    admin = tools.classify_privileges(
        tools.parse_grants(["GRANT ALL PRIVILEGES ON *.* TO `root`@`%` WITH GRANT OPTION"])[0]
    )
    assert admin["level"] == "admin" and admin["tools"]["top_queries"] is True
    ro = tools.classify_privileges({"shop.*": {"SELECT"}, "*.*": {"SLAVE MONITOR"}})
    assert ro["level"] == "read_only" and ro["issues"] == [] and ro["tools"]["replication_status"] is True


def test_summarize_plan() -> None:
    plan: dict[str, Any] = {
        "query_block": {
            "select_id": 1,
            "filesort": {
                "sort_key": "o.total desc",
                "temporary_table": {
                    "nested_loop": [
                        {"table": {"table_name": "o", "access_type": "ALL", "rows": 20000, "filtered": 100}},
                        {"block-nl-join": {"table": {"table_name": "i", "access_type": "ALL", "rows": 50}}},
                    ]
                },
            },
        }
    }
    s = tools.summarize_plan(plan)
    assert [t["table_name"] for t in s["tables"]] == ["o", "i"]
    assert len(s["notes"]) == 4
    assert s["notes"][0].startswith("Extra sort step")
    assert any("Full table scan of o" in n for n in s["notes"])


def test_redundant_indexes() -> None:
    found = tools.redundant_indexes(
        {
            "orders": {
                "PRIMARY": (True, ["id"], "BTREE"),
                "idx_customer": (False, ["customer_id"], "BTREE"),
                "idx_customer_created": (False, ["customer_id", "created_at"], "BTREE"),
                "uk_code": (True, ["code"], "BTREE"),
                "ft_note": (False, ["note"], "FULLTEXT"),
            }
        }
    )
    assert [(f["index"], f["covered_by"]) for f in found] == [("idx_customer", "idx_customer_created")]
    assert found[0]["suggested_sql"] == "ALTER TABLE `orders` DROP INDEX `idx_customer`"


def test_jsonable() -> None:
    value = {"a": Decimal("1.50"), "b": Decimal("3"), "c": dt.datetime(2026, 12, 29, 8, 0), "d": [b"x"]}
    assert tools.jsonable(value) == {"a": 1.5, "b": 3, "c": "2026-12-29 08:00:00", "d": ["x"]}
