"""Connection settings from environment variables and the OS keyring.

The password is never part of any tool output or log message.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

SslMode = Literal["verify-full", "verify-ca", "require", "disable"]
SSL_MODES: tuple[SslMode, ...] = ("verify-full", "verify-ca", "require", "disable")
KEYRING_SERVICE = "vdb-mariadb-mcp"


class ConfigError(Exception):
    """Missing or invalid configuration."""


def keyring_service_user(user: str, host: str) -> str:
    """Account name under which the password is stored in the OS keyring."""
    return f"{user}@{host}"


def _keyring_password(user: str, host: str) -> str | None:
    try:
        import keyring
    except ImportError:
        return None
    try:
        value = keyring.get_password(KEYRING_SERVICE, keyring_service_user(user, host))
    except Exception:  # no usable keyring backend
        return None
    return value if isinstance(value, str) else None


@dataclass(frozen=True)
class Settings:
    host: str
    user: str
    password: str = field(repr=False)
    port: int = 3306
    database: str | None = None
    ssl_mode: SslMode = "verify-full"
    ssl_ca: str | None = None
    statement_timeout: float = 15.0
    max_rows: int = 100

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        """Reads ``VDB_MARIADB_*`` variables; the password may come from the keyring."""
        e = os.environ if env is None else env
        host = e.get("VDB_MARIADB_HOST", "").strip()
        user = e.get("VDB_MARIADB_USER", "").strip()
        if not host or not user:
            raise ConfigError(
                "set VDB_MARIADB_HOST and VDB_MARIADB_USER (connection details are in the customer portal)"
            )
        password = e.get("VDB_MARIADB_PASSWORD") or _keyring_password(user, host)
        if password is None:
            raise ConfigError(
                "no password: set VDB_MARIADB_PASSWORD or store it with `vdb-mariadb-mcp set-password` (OS keyring)"
            )
        ssl_mode = e.get("VDB_MARIADB_SSL_MODE", "verify-full").strip().lower()
        if ssl_mode not in SSL_MODES:
            raise ConfigError(f"VDB_MARIADB_SSL_MODE must be one of {', '.join(SSL_MODES)}")
        try:
            port = int(e.get("VDB_MARIADB_PORT", "3306"))
            timeout = float(e.get("VDB_MARIADB_STATEMENT_TIMEOUT", "15"))
            max_rows = int(e.get("VDB_MARIADB_MAX_ROWS", "100"))
        except ValueError as exc:
            raise ConfigError(f"invalid number in configuration: {exc}") from None
        return cls(
            host=host,
            user=user,
            password=password,
            port=port,
            database=e.get("VDB_MARIADB_DATABASE") or None,
            ssl_mode=ssl_mode,
            ssl_ca=e.get("VDB_MARIADB_SSL_CA") or None,
            statement_timeout=timeout,
            max_rows=max(1, min(max_rows, 1000)),
        )

    def describe(self) -> dict[str, object]:
        """Safe summary for tool output (no password)."""
        return {
            "host": self.host,
            "port": self.port,
            "user": self.user,
            "database": self.database,
            "ssl_mode": self.ssl_mode,
            "ssl_ca": self.ssl_ca,
        }
