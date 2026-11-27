from __future__ import annotations

import asyncio
import json
import logging
import signal
from datetime import UTC, datetime

from pywebpush import webpush

from app.application.notifications.delivery import deliver_notifications
from app.core.config import get_settings
from app.db.session import get_session_factory
from app.domain.notifications.policy import GENERIC_BODY, GENERIC_TITLE
from app.infrastructure.notifications.webpush import resolve_public_host, send_webpush
from app.infrastructure.persistence.sqlalchemy.push_deliveries import SqlAlchemyDeliveryQueue
from app.db.session import dispose_engine
from app.core.observability import configure_logging
from app.workers.health import heartbeat

logger = logging.getLogger(__name__)

GENERIC_PAYLOAD = json.dumps({"title": GENERIC_TITLE, "body": GENERIC_BODY, "url": "/hoy"}, ensure_ascii=False)


async def run_once(*, stop=None, progress=None) -> int:
    settings = get_settings()
    if not settings.vapid_private_key or not settings.vapid_public_key:
        return 0
    sessions = get_session_factory()
    if sessions is None:
        raise RuntimeError("El worker de notificaciones requiere PostgreSQL.")
    queue = SqlAlchemyDeliveryQueue(sessions)

    async def send(job):
        if progress:
            progress(True)
        return await asyncio.to_thread(
            send_webpush,
            job,
            settings,
            GENERIC_PAYLOAD,
            send=webpush,
            resolve=resolve_public_host,
            now=datetime.now(UTC),
        )

    return await deliver_notifications(
        queue, send, lambda: datetime.now(UTC), should_stop=stop.is_set if stop else None
    )


async def main(stop=None) -> None:
    configure_logging()
    supplied_stop = stop is not None
    stop = stop or asyncio.Event()
    loop = asyncio.get_running_loop()
    if not supplied_stop:
        for kind in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(kind, stop.set)
            except NotImplementedError:
                signal.signal(kind, lambda *_args: loop.call_soon_threadsafe(stop.set))
    heartbeat(False)
    try:
        while not stop.is_set():
            try:
                await run_once(stop=stop, progress=heartbeat)
                heartbeat(True)
            except Exception as exc:
                heartbeat(False)
                logger.error(
                    "worker_cycle_failed", extra={"event": "worker_cycle_failed", "error_kind": type(exc).__name__}
                )
            try:
                await asyncio.wait_for(stop.wait(), timeout=get_settings().notification_poll_seconds)
            except TimeoutError:
                pass
    finally:
        heartbeat(False)
        await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
