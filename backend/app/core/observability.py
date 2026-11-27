import json
import logging
from contextvars import ContextVar
from datetime import UTC, datetime


request_id = ContextVar("request_id", default=None)


class OperationalFormatter(logging.Formatter):
    def format(self, record):
        # Do not serialize arbitrary messages, args, extra fields or tracebacks.
        value = {
            "time": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "event": getattr(record, "event", "application_event"),
            "request_id": request_id.get(),
        }
        for field in ("method", "route", "status_code", "duration_ms", "error_kind"):
            if hasattr(record, field):
                value[field] = getattr(record, field)
        return json.dumps(value, ensure_ascii=True)


def configure_logging():
    logger = logging.getLogger("app")
    handler = logging.StreamHandler()
    handler.setFormatter(OperationalFormatter())
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False
    for name in ("httpx", "httpcore", "sqlalchemy.engine"):
        logging.getLogger(name).setLevel(logging.WARNING)
