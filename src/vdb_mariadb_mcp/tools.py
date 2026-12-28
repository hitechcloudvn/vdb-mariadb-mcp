"""Tool implementations. Every function only reads; none executes user SQL other
than ``EXPLAIN``/``ANALYZE`` of a validated SELECT inside a read-only session."""

from __future__ import annotations

import datetime as dt
import json
import re
from collections.abc import Iterable
from decimal import Decimal
from typing import Any, Literal

from .db import Database, DatabaseError, Row, error_code, run
from .plans import OFFERED_VERSIONS, PORTAL
from .sqlguard import ensure_select
from .versions import parse_version

AGENT_KIT = "https://github.com/hitechcloudvn/vdb-mariadb-agent-kit"
SYSTEM_SCHEMAS = ("mysql", "information_schema", "performance_schema", "sys")
VECTOR_NOTE = (
    "MariaDB Vector (VECTOR type, VEC_DISTANCE_*, VECTOR INDEX) needs MariaDB 11.8. vDB MariaDB offers "
    "11.8 LTS, 11.4 LTS and 10.11 LTS: choose 11.8 LTS when ordering in the customer portal "
    f"({PORTAL}) or ask HiTechCloud support about moving an existing service."
)


def jsonable(value: Any) -> Any:
    """Converts DB values (Decimal, datetime, bytes) into JSON-friendly ones."""
    if isinstance(value, dict):
        return {k: jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [jsonable(v) for v in value]
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dt.datetime | dt.date | dt.time | dt.timedelta):
        return str(value)
    if isinstance(value, bytes | bytearray):
        return value.decode("utf-8", "replace")
    return value


def jsonable_dict(value: dict[str, Any]) -> dict[str, Any]:
    return {k: jsonable(v) for k, v in value.items()}


# -- check_connection -----------------------------------------------------------


def check_connection(db: Database) -> dict[str, Any]:
    with db.session() as conn:
        info = run(
            conn,
            "SELECT VERSION() AS version, CURRENT_USER() AS current_user_name, DATABASE() AS database_name, "
            "@@read_only AS read_only, @@version_comment AS version_comment",
        )[0]
        status = {
            r["Variable_name"]: r["Value"]
            for r in run(conn, "SHOW SESSION STATUS WHERE Variable_name IN ('Ssl_cipher', 'Ssl_version')")
        }
    version = parse_version(str(info["version"]))
    mode = db.settings.ssl_mode
    cipher = status.get("Ssl_cipher") or None
    warnings: list[str] = []
    if not cipher:
        warnings.append("The connection is NOT encrypted. Use TLS (VDB_MARIADB_SSL_MODE=verify-full) for vDB.")
    elif mode == "require":
        warnings.append(
            "TLS is used but the server certificate is not verified; set VDB_MARIADB_SSL_CA and verify-full."
        )
    elif mode == "verify-ca":
        warnings.append("The certificate chain is verified but not the host name; prefer verify-full.")
    if version.lts_line is None:
        warnings.append(
            f"Server {version.line} is not one of the vDB MariaDB LTS lines ({', '.join(OFFERED_VERSIONS)})."
        )
    if info["read_only"]:
        warnings.append("The server is read-only (a replica or in maintenance); writes go to the primary.")
    return jsonable_dict(
        {
            "connected": True,
            "connection": db.settings.describe(),
            "server_version": version.raw,
            "version_comment": info["version_comment"],
            "mariadb_line": version.line,
            "vdb_lts_line": version.lts_line,
            "vector_support": version.supports_vector,
            "current_user": info["current_user_name"],
            "database": info["database_name"],
            "read_only": bool(info["read_only"]),
            "tls": {
                "encrypted": bool(cipher),
                "cipher": cipher,
                "protocol": status.get("Ssl_version") or None,
                "certificate_verified": bool(cipher) and mode in ("verify-full", "verify-ca"),
                "hostname_verified": bool(cipher) and mode == "verify-full",
            },
            "warnings": warnings,
        }
    )


# -- check_account_privileges ---------------------------------------------------

_GRANT_RE = re.compile(r"^GRANT (?P<privs>.+?) ON (?P<target>(?:PROCEDURE |FUNCTION |PACKAGE )?\S+) TO ", re.IGNORECASE)
_ROLE_RE = re.compile(r"^GRANT (?P<role>`[^`]+`|\S+) TO ", re.IGNORECASE)
READ_PRIVILEGES = frozenset({"SELECT", "SHOW VIEW", "SHOW DATABASES", "PROCESS", "USAGE"})
MONITOR_PRIVILEGES = frozenset({"SLAVE MONITOR", "REPLICA MONITOR", "REPLICATION CLIENT", "BINLOG MONITOR"})
ADMIN_PRIVILEGES = frozenset(
    {
        "ALL PRIVILEGES",
        "ALL",
        "SUPER",
        "FILE",
        "GRANT OPTION",
        "CREATE USER",
        "SHUTDOWN",
        "RELOAD",
        "READ_ONLY ADMIN",
        "CONNECTION ADMIN",
        "BINLOG ADMIN",
        "REPLICATION MASTER ADMIN",
        "REPLICATION SLAVE ADMIN",
        "SET USER",
        "FEDERATED ADMIN",
    }
)


def _split_privileges(text: str) -> list[str]:
    out, depth, cur = [], 0, ""
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return [re.sub(r"\s*\(.*\)$", "", p.strip()).upper() for p in out if p.strip()]


def parse_grants(lines: Iterable[str]) -> tuple[dict[str, set[str]], list[str]]:
    """``SHOW GRANTS`` lines -> ({target: privileges}, roles). Password hashes are dropped."""
    targets: dict[str, set[str]] = {}
    roles: list[str] = []
    for line in lines:
        line = line.strip()
        m = _GRANT_RE.match(line)
        if m:
            target = m.group("target").replace("`", "")
            privs = set(_split_privileges(m.group("privs")))
            if re.search(r"\bGRANT OPTION\b", line[m.end() :], re.IGNORECASE):
                privs.add("GRANT OPTION")
            privs.discard("USAGE")
            if privs:
                targets.setdefault(target, set()).update(privs)
            continue
        r = _ROLE_RE.match(line)
        if r:
            roles.append(r.group("role").replace("`", ""))
    return targets, roles


def classify_privileges(targets: dict[str, set[str]]) -> dict[str, Any]:
    everything = set().union(*targets.values()) if targets else set()
    admin = sorted(everything & ADMIN_PRIVILEGES)
    writes = sorted(everything - READ_PRIVILEGES - MONITOR_PRIVILEGES - ADMIN_PRIVILEGES)
    level = "admin" if admin else "read_write" if writes else "read_only"
    issues: list[str] = []
    if admin:
        issues.append(f"Administrative privileges {admin}: never give these to an AI agent.")
    if writes:
        issues.append(f"Write/DDL privileges {writes}: an agent that only analyses data should not have them.")
    if any(t.startswith("*.") for t in targets if targets[t] - MONITOR_PRIVILEGES - {"PROCESS"}):
        issues.append("Privileges on *.* (all databases): limit the account to the application schema.")
    can = {
        "explain_and_schema": bool(everything & {"SELECT", "ALL PRIVILEGES", "ALL"}),
        "top_queries": any(
            t in ("*.*", "performance_schema.*") and ({"SELECT", "ALL PRIVILEGES", "ALL"} & p)
            for t, p in targets.items()
        ),
        "replication_status": bool(everything & (MONITOR_PRIVILEGES | {"SUPER", "ALL PRIVILEGES", "ALL"})),
    }
    return {"level": level, "issues": issues, "tools": can}


def check_account_privileges(db: Database) -> dict[str, Any]:
    with db.session() as conn:
        user = run(conn, "SELECT CURRENT_USER() AS u")[0]["u"]
        lines = [next(iter(r.values())) for r in run(conn, "SHOW GRANTS")]
        try:
            create = str(next(iter(run(conn, "SHOW CREATE USER CURRENT_USER")[0].values())))
        except DatabaseError:
            create = ""
    targets, roles = parse_grants(str(x) for x in lines)
    result = classify_privileges(targets)
    limits: dict[str, Any] = {}
    if create:
        limits["require_ssl"] = bool(re.search(r"REQUIRE (SSL|X509|ISSUER|SUBJECT)", create, re.IGNORECASE))
        m = re.search(r"MAX_USER_CONNECTIONS (\d+)", create, re.IGNORECASE)
        limits["max_user_connections"] = int(m.group(1)) if m else None
        m = re.search(r"MAX_STATEMENT_TIME ([\d.]+)", create, re.IGNORECASE)
        limits["max_statement_time"] = float(m.group(1)) if m else None
        if not limits["require_ssl"]:
            result["issues"].append("The account does not REQUIRE SSL.")
        if not limits["max_user_connections"]:
            result["issues"].append("MAX_USER_CONNECTIONS is not set.")
    return {
        "account": user,
        "privileges": {t: sorted(p) for t, p in sorted(targets.items())},
        "roles": roles,
        "limits": limits,
        **result,
        "recommendation": (
            "Use a dedicated least-privilege account per agent. Generate one with "
            f"`vdb-agent-kit grants --role readonly --db <app>` ({AGENT_KIT}); add PROCESS (role explain) "
            "to inspect running queries, SELECT on performance_schema for top_queries and SLAVE MONITOR "
            "for replication_status."
        ),
    }


# -- top_queries ----------------------------------------------------------------

TopOrder = Literal["total_time", "avg_time", "executions", "rows_examined", "no_index"]
_ORDER_COLUMNS: dict[str, str] = {
    "total_time": "SUM_TIMER_WAIT",
    "avg_time": "AVG_TIMER_WAIT",
    "executions": "COUNT_STAR",
    "rows_examined": "SUM_ROWS_EXAMINED",
    "no_index": "SUM_NO_INDEX_USED",
}


def _performance_schema_on(conn: Any) -> bool:
    return bool(run(conn, "SELECT @@performance_schema AS on_")[0]["on_"])


PS_OFF = {
    "available": False,
    "reason": "performance_schema is OFF on this server.",
    "next_steps": (
        "performance_schema is a server start-up option. On vDB MariaDB ask HiTechCloud support to enable it, "
        "or analyse the slow query log. Locally: start mariadbd with --performance-schema=ON."
    ),
}


def top_queries(
    db: Database, limit: int = 10, order_by: TopOrder = "total_time", schema: str | None = None
) -> dict[str, Any]:
    column = _ORDER_COLUMNS[order_by]
    limit = max(1, min(limit, db.settings.max_rows))
    with db.session() as conn:
        if not _performance_schema_on(conn):
            return dict(PS_OFF)
        where = ["DIGEST_TEXT IS NOT NULL", "DIGEST_TEXT NOT LIKE %s", "(SCHEMA_NAME IS NULL OR SCHEMA_NAME NOT IN %s)"]
        args: list[Any] = ["%performance_schema%", SYSTEM_SCHEMAS]
        if schema:
            where.append("SCHEMA_NAME = %s")
            args.append(schema)
        args.append(limit)
        try:
            rows = run(
                conn,
                "SELECT SCHEMA_NAME AS schema_name, DIGEST AS digest, DIGEST_TEXT AS query, COUNT_STAR AS executions, "
                "ROUND(SUM_TIMER_WAIT / 1e12, 6) AS total_time_s, ROUND(AVG_TIMER_WAIT / 1e12, 6) AS avg_time_s, "
                "ROUND(MAX_TIMER_WAIT / 1e12, 6) AS max_time_s, SUM_ROWS_EXAMINED AS rows_examined, "
                "SUM_ROWS_SENT AS rows_sent, SUM_NO_INDEX_USED AS no_index_used, "
                "SUM_CREATED_TMP_DISK_TABLES AS tmp_disk_tables, SUM_SORT_ROWS AS sort_rows, "
                "FIRST_SEEN AS first_seen, LAST_SEEN AS last_seen "
                "FROM performance_schema.events_statements_summary_by_digest "
                f"WHERE {' AND '.join(where)} ORDER BY {column} DESC LIMIT %s",
                args,
            )
        except DatabaseError as exc:
            if error_code(exc) in (1142, 1044):
                return {
                    "available": False,
                    "reason": str(exc),
                    "next_steps": "Grant SELECT ON performance_schema.* to this account (read-only).",
                }
            raise
    for r in rows:
        r["rows_examined_per_row_sent"] = round(r["rows_examined"] / r["rows_sent"], 1) if r["rows_sent"] else None
    return {"available": True, "order_by": order_by, "queries": jsonable(rows)}


# -- explain_query --------------------------------------------------------------


def _walk(node: Any, path: str = "") -> Iterable[tuple[str, str, Any]]:
    if isinstance(node, dict):
        for k, v in node.items():
            yield path, k, v
            yield from _walk(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _walk(v, f"{path}[{i}]")


def summarize_plan(plan: dict[str, Any]) -> dict[str, Any]:
    tables: list[dict[str, Any]] = []
    notes: list[str] = []
    seen: set[str] = set()
    for _path, key, value in _walk(plan):
        if key == "table" and isinstance(value, dict) and "table_name" in value:
            t = {
                k: value.get(k)
                for k in ("table_name", "access_type", "key", "rows", "r_rows", "filtered", "r_filtered")
            }
            t["attached_condition"] = value.get("attached_condition")
            tables.append({k: v for k, v in t.items() if v is not None})
            rows = value.get("r_rows", value.get("rows")) or 0
            if value.get("access_type") in ("ALL", "hash_ALL") and float(rows) >= 1000:
                notes.append(
                    f"Full table scan of {value['table_name']} (~{rows} rows): consider an index on the filtered columns."
                )
        elif key in ("filesort", "temporary_table", "block-nl-join") and key not in seen:
            seen.add(key)
            notes.append(
                {
                    "filesort": "Extra sort step (filesort): an index matching ORDER BY/GROUP BY can avoid it.",
                    "temporary_table": "Temporary table for GROUP BY/DISTINCT/UNION: large ones spill to disk.",
                    "block-nl-join": "Join buffer (block nested loop): the join column of the inner table has no usable index.",
                }[key]
            )
    return {"tables": tables, "notes": notes}


def explain_query(db: Database, sql: str, analyze: bool = False) -> dict[str, Any]:
    stmt = ensure_select(sql)
    prefix = "ANALYZE FORMAT=JSON " if analyze else "EXPLAIN FORMAT=JSON "
    with db.session() as conn:
        rows = run(conn, prefix + stmt)
    raw = next(iter(rows[0].values())) if rows else "{}"
    plan = json.loads(raw)
    return {"analyzed": analyze, "statement": stmt, **summarize_plan(plan), "plan": plan}


# -- index_suggestions ----------------------------------------------------------


def _schema(conn: Any, schema: str | None) -> str:
    name = schema or run(conn, "SELECT DATABASE() AS d")[0]["d"]
    if not name:
        raise DatabaseError("no schema: pass schema or set VDB_MARIADB_DATABASE")
    return str(name)


def redundant_indexes(indexes: dict[str, dict[str, tuple[bool, list[str], str]]]) -> list[dict[str, Any]]:
    """Index A is redundant when its columns are a leading prefix of index B (A not unique)."""
    found = []
    for table, idx in sorted(indexes.items()):
        for name, (unique, cols, kind) in sorted(idx.items()):
            if unique or kind != "BTREE":
                continue
            for other, (_u, other_cols, other_kind) in sorted(idx.items()):
                if (
                    other != name
                    and other_kind == "BTREE"
                    and other_cols[: len(cols)] == cols
                    and (len(other_cols) > len(cols) or other < name)
                ):
                    found.append(
                        {
                            "kind": "redundant_index",
                            "table": table,
                            "index": name,
                            "covered_by": other,
                            "detail": f"({', '.join(cols)}) is a prefix of {other} ({', '.join(other_cols)}).",
                            "suggested_sql": f"ALTER TABLE `{table}` DROP INDEX `{name}`",
                        }
                    )
                    break
    return found


def index_suggestions(db: Database, schema: str | None = None) -> dict[str, Any]:
    suggestions: list[dict[str, Any]] = []
    with db.session() as conn:
        name = _schema(conn, schema)
        for r in run(
            conn,
            "SELECT t.TABLE_NAME AS t, t.TABLE_ROWS AS n FROM information_schema.TABLES t "
            "WHERE t.TABLE_SCHEMA = %s AND t.TABLE_TYPE = 'BASE TABLE' AND NOT EXISTS ("
            "SELECT 1 FROM information_schema.TABLE_CONSTRAINTS c WHERE c.TABLE_SCHEMA = t.TABLE_SCHEMA "
            "AND c.TABLE_NAME = t.TABLE_NAME AND c.CONSTRAINT_TYPE = 'PRIMARY KEY') ORDER BY t.TABLE_NAME",
            [name],
        ):
            suggestions.append(
                {
                    "kind": "missing_primary_key",
                    "table": r["t"],
                    "detail": f"No PRIMARY KEY (~{r['n']} rows): replication, HA failover and Galera need one.",
                }
            )
        indexes: dict[str, dict[str, tuple[bool, list[str], str]]] = {}
        for r in run(
            conn,
            "SELECT TABLE_NAME AS t, INDEX_NAME AS i, NON_UNIQUE AS nu, COLUMN_NAME AS c, INDEX_TYPE AS k "
            "FROM information_schema.STATISTICS WHERE TABLE_SCHEMA = %s ORDER BY TABLE_NAME, INDEX_NAME, SEQ_IN_INDEX",
            [name],
        ):
            entry = indexes.setdefault(r["t"], {}).setdefault(r["i"], (not r["nu"], [], r["k"]))
            entry[1].append(str(r["c"]).lower())
        suggestions.extend(redundant_indexes(indexes))
        fks: dict[tuple[str, str], list[str]] = {}
        for r in run(
            conn,
            "SELECT TABLE_NAME AS t, CONSTRAINT_NAME AS n, COLUMN_NAME AS c FROM information_schema.KEY_COLUMN_USAGE "
            "WHERE TABLE_SCHEMA = %s AND REFERENCED_TABLE_NAME IS NOT NULL ORDER BY TABLE_NAME, CONSTRAINT_NAME, ORDINAL_POSITION",
            [name],
        ):
            fks.setdefault((r["t"], r["n"]), []).append(str(r["c"]).lower())
        for (table, fk), cols in sorted(fks.items()):
            if not any(ix[1][: len(cols)] == cols for ix in indexes.get(table, {}).values()):
                suggestions.append(
                    {
                        "kind": "foreign_key_without_index",
                        "table": table,
                        "detail": f"Foreign key {fk} ({', '.join(cols)}) has no index starting with its columns.",
                        "suggested_sql": f"ALTER TABLE `{table}` ADD INDEX `idx_{'_'.join(cols)}` ({', '.join(cols)})",
                    }
                )
        usage: dict[str, Any] = {"performance_schema": False}
        if _performance_schema_on(conn):
            usage["performance_schema"] = True
            try:
                usage["unused_indexes_since_start"] = run(
                    conn,
                    "SELECT OBJECT_NAME AS table_name, INDEX_NAME AS index_name "
                    "FROM performance_schema.table_io_waits_summary_by_index_usage "
                    "WHERE OBJECT_SCHEMA = %s AND INDEX_NAME IS NOT NULL AND INDEX_NAME <> 'PRIMARY' AND COUNT_STAR = 0 "
                    "ORDER BY OBJECT_NAME, INDEX_NAME",
                    [name],
                    limit=db.settings.max_rows,
                )
                usage["queries_without_index"] = run(
                    conn,
                    "SELECT DIGEST_TEXT AS query, COUNT_STAR AS executions, SUM_NO_INDEX_USED AS no_index_used, "
                    "SUM_ROWS_EXAMINED AS rows_examined FROM performance_schema.events_statements_summary_by_digest "
                    "WHERE SCHEMA_NAME = %s AND SUM_NO_INDEX_USED > 0 AND DIGEST_TEXT NOT LIKE %s "
                    "ORDER BY SUM_ROWS_EXAMINED DESC LIMIT 10",
                    [name, "%information_schema%"],
                )
            except DatabaseError as exc:
                usage["error"] = str(exc)
    return jsonable_dict(
        {
            "schema": name,
            "suggestions": suggestions,
            "usage": usage,
            "note": "Suggestions are for review only; this server never changes the schema. Check with EXPLAIN (explain_query) first.",
        }
    )


# -- vector_status --------------------------------------------------------------


def vector_status(db: Database, schema: str | None = None) -> dict[str, Any]:
    with db.session() as conn:
        version = parse_version(str(run(conn, "SELECT VERSION() AS v")[0]["v"]))
        if not version.supports_vector:
            return {"supported": False, "server_version": version.raw, "message": VECTOR_NOTE}
        where, args = ("TABLE_SCHEMA = %s", [schema]) if schema else ("TABLE_SCHEMA NOT IN %s", [SYSTEM_SCHEMAS])
        columns = run(
            conn,
            "SELECT TABLE_SCHEMA AS schema_name, TABLE_NAME AS table_name, COLUMN_NAME AS column_name, "
            f"COLUMN_TYPE AS column_type FROM information_schema.COLUMNS WHERE DATA_TYPE = 'vector' AND {where} "
            "ORDER BY TABLE_SCHEMA, TABLE_NAME, ORDINAL_POSITION",
            args,
            limit=db.settings.max_rows,
        )
        indexes = run(
            conn,
            "SELECT TABLE_SCHEMA AS schema_name, TABLE_NAME AS table_name, INDEX_NAME AS index_name, "
            f"COLUMN_NAME AS column_name FROM information_schema.STATISTICS WHERE INDEX_TYPE = 'VECTOR' AND {where} "
            "ORDER BY TABLE_SCHEMA, TABLE_NAME, INDEX_NAME",
            args,
            limit=db.settings.max_rows,
        )
        settings = {r["Variable_name"]: r["Value"] for r in run(conn, "SHOW VARIABLES LIKE 'mhnsw%'")}
    indexed = {(i["schema_name"], i["table_name"], i["column_name"]) for i in indexes}
    for c in columns:
        c["indexed"] = (c["schema_name"], c["table_name"], c["column_name"]) in indexed
    notes = [
        f"Vector column {c['table_name']}.{c['column_name']} has no VECTOR INDEX: similarity searches scan the whole table."
        for c in columns
        if not c["indexed"]
    ]
    return jsonable_dict(
        {
            "supported": True,
            "server_version": version.raw,
            "vector_columns": columns,
            "vector_indexes": indexes,
            "mhnsw_settings": settings,
            "notes": notes,
        }
    )


# -- replication_status ---------------------------------------------------------

_REPLICA_FIELDS = (
    "Connection_name",
    "Slave_IO_Running",
    "Slave_SQL_Running",
    "Seconds_Behind_Master",
    "Slave_SQL_Running_State",
    "Last_IO_Errno",
    "Last_IO_Error",
    "Last_SQL_Errno",
    "Last_SQL_Error",
    "Using_Gtid",
    "Gtid_IO_Pos",
    "Gtid_Slave_Pos",
)


def replication_status(db: Database) -> dict[str, Any]:
    with db.session() as conn:
        server = run(
            conn,
            "SELECT @@read_only AS read_only, @@log_bin AS log_bin, @@gtid_current_pos AS gtid_current_pos, "
            "@@gtid_binlog_pos AS gtid_binlog_pos",
        )[0]
        try:
            replicas: list[Row] | None = run(conn, "SHOW ALL SLAVES STATUS")
            error = None
        except DatabaseError as exc:
            replicas, error = None, str(exc)
    result: dict[str, Any] = {
        "read_only": bool(server["read_only"]),
        "binary_log": bool(server["log_bin"]),
        "gtid_current_pos": server["gtid_current_pos"],
        "gtid_binlog_pos": server["gtid_binlog_pos"],
        "note": "On vDB MariaDB, read replica endpoints and HA status are shown in the customer portal.",
    }
    if replicas is None:
        result["role"] = "unknown"
        result["replica_status_available"] = False
        result["reason"] = f"{error}. Needs the SLAVE MONITOR (REPLICA MONITOR) privilege."
        return jsonable_dict(result)
    channels = [{k: r.get(k) for k in _REPLICA_FIELDS if k in r} for r in replicas]
    healthy = all(c.get("Slave_IO_Running") == "Yes" and c.get("Slave_SQL_Running") == "Yes" for c in channels)
    result.update(
        {
            "role": "replica" if channels else ("read-only server" if server["read_only"] else "primary or standalone"),
            "replica_status_available": True,
            "channels": channels,
            "healthy": healthy if channels else None,
            "max_seconds_behind": max(
                (int(str(c["Seconds_Behind_Master"])) for c in channels if c.get("Seconds_Behind_Master") is not None),
                default=None,
            ),
        }
    )
    return jsonable_dict(result)
