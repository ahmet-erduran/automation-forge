import json
import logging
import sys
from datetime import UTC, datetime


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        event = {
            "time": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        return json.dumps(
            event
            | {
                key: getattr(record, key)
                for key in (
                    "execution_id",
                    "workflow",
                    "status",
                    "error_code",
                    "ready",
                    "oldest_ready_seconds",
                    "expired_leases",
                    "threshold_seconds",
                    "alert",
                )
                if hasattr(record, key)
            }
        )


def configure_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("forge")
    logger.handlers[:] = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False
    # HTTP clients log full URLs at INFO, and webhook URLs commonly embed a secret in the path.
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
