"""Portable JSON logs with an explicit non-PII field allowlist."""
from datetime import datetime, timezone
import json
import logging
import re


class SafeJsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        event = record.msg if isinstance(record.msg, str) and record.msg in {"request_completed", "request_failed", "authorization_denied"} else "application_event"
        value = {"time": datetime.now(timezone.utc).isoformat(), "level": record.levelname,
                 "logger": record.name, "event": event}
        for name in ("request_id", "user_id", "organization_id", "branch_id", "permission_code", "scope", "exception_type"):
            item = getattr(record, name, None)
            if isinstance(item, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", item):
                value[name] = item
        for name in ("status", "duration_ms"):
            item = getattr(record, name, None)
            if isinstance(item, (int, float)):
                value[name] = item
        method = getattr(record, "method", None)
        if method in {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"}:
            value["method"] = method
        # Supplied only by the request middleware from the matched route template.
        route = getattr(record, "route_template", None)
        if isinstance(route, str) and len(route) <= 200:
            value["route"] = route
        if record.exc_info and record.exc_info[0]:
            value["exception_type"] = record.exc_info[0].__name__
        return json.dumps(value, separators=(",", ":"), ensure_ascii=True)


def logging_config() -> dict:
    return {
        "version": 1, "disable_existing_loggers": False,
        "formatters": {"safe": {"()": "app.core.operational_logging.SafeJsonFormatter"}},
        "handlers": {"console": {"class": "logging.StreamHandler", "stream": "ext://sys.stdout", "formatter": "safe"}},
        "loggers": {
            "beauty.requests": {"handlers": ["console"], "level": "INFO", "propagate": False},
            "app": {"handlers": ["console"], "level": "INFO", "propagate": False},
            "uvicorn": {"handlers": ["console"], "level": "INFO", "propagate": False},
            "uvicorn.access": {"handlers": [], "level": "CRITICAL", "propagate": False},
            "sqlalchemy": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        },
        "root": {"handlers": ["console"], "level": "WARNING"},
    }
