import json
import os
from pathlib import Path
import tempfile
import time


HEALTH_FILE = Path(tempfile.gettempdir()) / "app-medica-worker-health.json"


def heartbeat(healthy):
    temporary = HEALTH_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps({"pid": os.getpid(), "updated": time.time(), "healthy": healthy}), encoding="utf-8")
    temporary.replace(HEALTH_FILE)


def is_healthy(max_age):
    try:
        data = json.loads(HEALTH_FILE.read_text(encoding="utf-8"))
        os.kill(data["pid"], 0)
        return data["healthy"] is True and -5 <= time.time() - data["updated"] <= max_age
    except (OSError, ValueError, KeyError, TypeError):
        return False


if __name__ == "__main__":
    from app.core.config import get_settings

    raise SystemExit(0 if is_healthy(max(180, get_settings().notification_poll_seconds * 2 + 30)) else 1)
