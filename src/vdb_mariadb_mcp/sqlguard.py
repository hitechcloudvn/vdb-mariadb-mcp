"""Accepts exactly one read-only SELECT statement."""

from __future__ import annotations

import re


class NotSelectError(ValueError):
    """The statement is not a single plain SELECT."""


_COMMENT = re.compile(r"/\*(?![!M]).*?\*/|(?:--[ \t]|#)[^\n]*", re.DOTALL)
_STRING = re.compile(r"'(?:[^'\\]|\\.|'')*'|\"(?:[^\"\\]|\\.|\"\")*\"|`(?:[^`]|``)*`", re.DOTALL)
_FORBIDDEN = re.compile(
    r"\b(INTO\s+(OUT|DUMP)FILE|INTO\s+@|FOR\s+UPDATE|LOCK\s+IN\s+SHARE\s+MODE|FOR\s+SHARE)\b",
    re.IGNORECASE,
)
_WRITE_WORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|REPLACE|MERGE|CREATE|ALTER|DROP|TRUNCATE|RENAME|GRANT|REVOKE|"
    r"SET|CALL|DO|HANDLER|LOAD|LOCK|UNLOCK|SHUTDOWN|KILL|INSTALL|UNINSTALL)\b",
    re.IGNORECASE,
)


def ensure_select(sql: str) -> str:
    """Returns the statement without trailing ``;`` or raises :class:`NotSelectError`.

    Allowed: ``SELECT ...``, ``WITH ... SELECT ...`` and ``(SELECT ...) UNION ...``.
    Rejected: several statements, executable comments, ``SELECT ... INTO``,
    locking reads and anything that is not a query.
    """
    text = sql.strip()
    if "/*!" in text or "/*M!" in text:
        raise NotSelectError("executable comments (/*! ... */) are not allowed")
    code = _COMMENT.sub(" ", _STRING.sub("''", text)).strip()
    while code.endswith(";"):
        code = code[:-1].rstrip()
        text = text.rstrip().removesuffix(";").rstrip()
    if not code:
        raise NotSelectError("empty statement")
    if ";" in code:
        raise NotSelectError("only one statement is allowed")
    head = code.lstrip("( \t\r\n").split(None, 1)[0].upper() if code.lstrip("( \t\r\n") else ""
    if head not in ("SELECT", "WITH", "VALUES", "TABLE"):
        raise NotSelectError(f"only SELECT statements are allowed, got {head or 'nothing'}")
    if _FORBIDDEN.search(code):
        raise NotSelectError("SELECT ... INTO and locking reads are not allowed")
    if head == "WITH":
        # A CTE may only feed a SELECT, never UPDATE/DELETE.
        outside = re.sub(r"\([^()]*\)", " ", code)
        while re.search(r"\([^()]*\)", outside):
            outside = re.sub(r"\([^()]*\)", " ", outside)
        if _WRITE_WORDS.search(outside):
            raise NotSelectError("WITH must be followed by SELECT")
    return text
