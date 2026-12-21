"""Logging filters preventing OAuth codes, states, and sensitive query strings in logs."""

from __future__ import annotations

import logging
import re

_SENSITIVE_PATHS = ("/api/v1/auth/google/callback", "/api/v1/auth/google/start")
_QUERY_REDACT_RE = re.compile(
    r"(/api/v1/auth/google/(?:callback|start))\?[^\s\"']+",
    re.IGNORECASE,
)


def redact_sensitive_query_string(text: str) -> str:
    """Strip query parameters from OAuth callback/start URLs in log strings."""
    return _QUERY_REDACT_RE.sub(r"\1?<redacted>", text)


class SensitiveQueryRedactionFilter(logging.Filter):
    """Redacts OAuth authorization codes, states, and query strings from access logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str) and any(p in record.msg for p in _SENSITIVE_PATHS):
            record.msg = redact_sensitive_query_string(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_sensitive_query_string(arg)
                    if isinstance(arg, str) and any(p in arg for p in _SENSITIVE_PATHS)
                    else arg
                    for arg in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: (
                        redact_sensitive_query_string(v)
                        if isinstance(v, str) and any(p in v for p in _SENSITIVE_PATHS)
                        else v
                    )
                    for k, v in record.args.items()
                }
        return True


def install_access_log_redaction() -> None:
    """Attach SensitiveQueryRedactionFilter to Uvicorn's access logger idempotently."""
    access_logger = logging.getLogger("uvicorn.access")
    if any(isinstance(f, SensitiveQueryRedactionFilter) for f in access_logger.filters):
        return
    access_logger.addFilter(SensitiveQueryRedactionFilter())
