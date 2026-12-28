"""Server version helpers."""

from __future__ import annotations

import re
from dataclasses import dataclass

LTS_LINES = ("10.11", "11.4", "11.8")


@dataclass(frozen=True)
class ServerVersion:
    raw: str
    major: int
    minor: int
    patch: int

    @property
    def line(self) -> str:
        return f"{self.major}.{self.minor}"

    @property
    def is_mariadb(self) -> bool:
        return "mariadb" in self.raw.lower()

    @property
    def lts_line(self) -> str | None:
        """10.11, 11.4 or 11.8 when the server runs one of the vDB LTS lines."""
        return self.line if self.is_mariadb and self.line in LTS_LINES else None

    @property
    def supports_vector(self) -> bool:
        """MariaDB Vector (VECTOR type, VECTOR INDEX) exists from 11.7 and is GA in 11.8."""
        return self.is_mariadb and (self.major, self.minor) >= (11, 7)


def parse_version(raw: str) -> ServerVersion:
    m = re.match(r"(\d+)\.(\d+)\.(\d+)", raw)
    if not m:
        raise ValueError(f"unrecognised server version {raw!r}")
    return ServerVersion(raw, int(m.group(1)), int(m.group(2)), int(m.group(3)))
