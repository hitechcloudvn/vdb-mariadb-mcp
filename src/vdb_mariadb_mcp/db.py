"""Short-lived, read-only database sessions (PyMySQL)."""

from __future__ import annotations

import ssl
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

import pymysql
import pymysql.cursors

from .config import Settings

Row = dict[str, Any]


class DatabaseError(Exception):
    """A database error with a message that is safe to show (no credentials)."""


def ssl_options(settings: Settings) -> ssl.SSLContext | dict[str, Any] | None:
    """PyMySQL ``ssl`` argument for the configured mode."""
    if settings.ssl_mode == "disable":
        return None
    if settings.ssl_mode == "require":
        return {"check_hostname": False, "verify_mode": "none"}
    ctx = ssl.create_default_context(cafile=settings.ssl_ca)
    ctx.check_hostname = settings.ssl_mode == "verify-full"
    ctx.verify_mode = ssl.CERT_REQUIRED
    return ctx


class Database:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @contextmanager
    def session(self) -> Iterator[Any]:
        s = self.settings
        try:
            conn = pymysql.connect(
                host=s.host,
                port=s.port,
                user=s.user,
                password=s.password,
                database=s.database,
                ssl=ssl_options(s),
                ssl_disabled=s.ssl_mode == "disable",  # PyMySQL otherwise tries TLS when the server offers it
                connect_timeout=10,
                read_timeout=int(s.statement_timeout) + 10,
                charset="utf8mb4",
                cursorclass=pymysql.cursors.DictCursor,
                autocommit=True,
            )
        except pymysql.err.MySQLError as exc:
            raise DatabaseError(f"cannot connect to {s.host}:{s.port} as {s.user}: {_safe(exc)}") from None
        except (OSError, ssl.SSLError) as exc:
            raise DatabaseError(f"cannot connect to {s.host}:{s.port}: {exc}") from None
        try:
            with conn.cursor() as cur:
                cur.execute("SET SESSION max_statement_time = %s", (s.statement_timeout,))
                cur.execute("SET SESSION TRANSACTION READ ONLY")
            yield conn
        finally:
            conn.close()

    def query(self, sql: str, args: Sequence[Any] | None = None, limit: int | None = None) -> list[Row]:
        with self.session() as conn:
            return run(conn, sql, args, limit)


def run(conn: Any, sql: str, args: Sequence[Any] | None = None, limit: int | None = None) -> list[Row]:
    try:
        with conn.cursor() as cur:
            cur.execute(sql, args)
            rows = cur.fetchmany(limit) if limit else cur.fetchall()
            return [dict(r) for r in rows]
    except pymysql.err.MySQLError as exc:
        raise DatabaseError(_safe(exc)) from None


def _safe(exc: BaseException) -> str:
    """``(1045, "Access denied ...")`` -> ``1045: Access denied ...``."""
    args: tuple[Any, ...] = tuple(getattr(exc, "args", ()))
    if len(args) >= 2:
        return f"{args[0]}: {args[1]}"
    return str(exc)


def error_code(exc: DatabaseError) -> int | None:
    head = str(exc).split(":", 1)[0]
    return int(head) if head.isdigit() else None
