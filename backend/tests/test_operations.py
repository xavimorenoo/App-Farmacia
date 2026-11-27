import asyncio
from dataclasses import replace
from datetime import UTC, datetime
import json
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from sqlalchemy.engine import make_url

from app.api import operations
from app.application.notifications.delivery import PushResult, deliver_notifications
from app.core.config import get_settings
from app.core.observability import OperationalFormatter, request_id
from app.db import session
from app.main import app
from app.workers import health, notification_worker


@pytest.mark.asyncio
async def test_live_and_legacy_health_do_not_claim_database_readiness(monkeypatch):
    monkeypatch.setattr(operations, "get_engine", lambda: None)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://test") as client:
        live = await client.get("/health/live")
        legacy = await client.get("/api/health")
        ready = await client.get("/health/ready")
    assert live.status_code == legacy.status_code == 200
    assert ready.status_code == 503 and ready.json() == {"status": "not_ready"}
    assert ready.headers["cache-control"] == "no-store"
    assert UUID(live.headers["x-request-id"]) != UUID(ready.headers["x-request-id"])


@pytest.mark.asyncio
@pytest.mark.parametrize("query_timeout", [False, True])
async def test_readiness_terminates_its_own_probe_without_awaiting_pool_cleanup(monkeypatch, query_timeout):
    connection = SimpleNamespace(
        execute=AsyncMock(side_effect=TimeoutError if query_timeout else None),
        fetch=AsyncMock(return_value=[{"version_num": operations.expected_revision()}]),
        terminate=Mock(),
        close=AsyncMock(),
    )
    connect = AsyncMock(return_value=connection)
    monkeypatch.setattr(operations.asyncpg, "connect", connect)
    engine = SimpleNamespace(url=make_url("postgresql+asyncpg://synthetic:unused@postgres/test"))
    assert await asyncio.wait_for(operations.database_ready(engine), timeout=0.2) is (not query_timeout)
    connection.terminate.assert_called_once()
    connection.close.assert_not_awaited()
    assert connect.call_args.kwargs["timeout"] == connect.call_args.kwargs["command_timeout"] == 1


@pytest.mark.asyncio
async def test_request_limits_cover_declared_and_chunked_bodies_and_hide_contents(caplog):
    caplog.set_level(logging.INFO, logger="app.api.operations")
    marker = b"PRIVATE-REQUEST-CONTENT"

    class Body(httpx.AsyncByteStream):
        async def __aiter__(self):
            for _ in range(20):
                yield marker * 1000

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://test") as client:
        declared = await client.post("/api/auth/register?token=PRIVATE-QUERY", content=marker * 20000)
        chunked = await client.post("/api/auth/register", content=Body())
    assert declared.status_code == chunked.status_code == 413
    assert "PRIVATE" not in declared.text + chunked.text + caplog.text
    completed = [record for record in caplog.records if getattr(record, "event", None) == "request_completed"]
    assert all(record.route == "<unmatched>" for record in completed)


@pytest.mark.asyncio
async def test_slow_upload_times_out_before_parsing_or_authentication():
    messages = []
    inner = AsyncMock()
    middleware = operations.RequestOperations(inner, body_timeout=0.01)

    async def receive():
        await asyncio.sleep(1)

    async def send(message):
        messages.append(message)

    await middleware({"type": "http", "path": "/api/auth/register", "method": "POST", "headers": []}, receive, send)
    assert messages[0]["status"] == 408
    inner.assert_not_awaited()


@pytest.mark.asyncio
async def test_body_limit_does_not_buffer_sse_responses_or_lose_request_context():
    sample = FastAPI()
    sample.add_middleware(operations.RequestOperations)

    @sample.post("/api/stream")
    async def stream():
        async def content():
            yield f"data: {request_id.get()}\n\n"
            await asyncio.sleep(0)
            yield "data: done\n\n"

        return StreamingResponse(content(), media_type="text/event-stream")

    async with httpx.AsyncClient(transport=httpx.ASGITransport(sample), base_url="http://test") as client:
        response = await client.post("/api/stream", json={})
    assert response.status_code == 200
    assert response.headers["x-request-id"] in response.text
    assert response.text.endswith("data: done\n\n")
    assert request_id.get() is None


def test_log_formatter_never_serializes_raw_message_arguments_or_exception():
    record = logging.LogRecord("app.test", logging.ERROR, "", 0, "PRIVATE %s", ("password-secret",), None)
    record.user_id = "private-user"
    record.event = "request_failed"
    record.error_kind = "RuntimeError"
    value = OperationalFormatter().format(record)
    assert "PRIVATE" not in value and "secret" not in value and "private-user" not in value
    assert json.loads(value)["event"] == "request_failed"


@pytest.mark.asyncio
async def test_pool_is_bounded_and_disposed_without_leaking_the_url(monkeypatch):
    settings = replace(get_settings(), database_url="postgresql+asyncpg://synthetic:unused@postgres/test")
    engine = SimpleNamespace(dispose=AsyncMock())
    arguments = {}

    def create(url, **kwargs):
        arguments.update(kwargs)
        return engine

    monkeypatch.setattr(session, "get_settings", lambda: settings)
    monkeypatch.setattr(session, "create_async_engine", create)
    monkeypatch.setattr(session, "_engine", None)
    monkeypatch.setattr(session, "_session_factory", None)
    assert session.get_engine() is engine
    assert arguments["pool_size"] + arguments["max_overflow"] == 10
    assert arguments["hide_parameters"] is True and arguments["pool_timeout"] == 5
    await session.dispose_engine()
    engine.dispose.assert_awaited_once()
    assert session._engine is None and session._session_factory is None


def test_worker_heartbeat_is_private_minimal_and_rejects_failed_or_stale_state(monkeypatch, tmp_path):
    monkeypatch.setattr(health, "HEALTH_FILE", tmp_path / "heartbeat.json")
    health.heartbeat(True)
    assert health.is_healthy(180)
    assert set(json.loads(health.HEALTH_FILE.read_text())) == {"pid", "updated", "healthy"}
    health.heartbeat(False)
    assert not health.is_healthy(180)
    health.HEALTH_FILE.write_text(json.dumps({"pid": 1, "updated": 0, "healthy": True}))
    monkeypatch.setattr(health.os, "kill", lambda *_: None)
    assert not health.is_healthy(180)


@pytest.mark.asyncio
async def test_worker_shutdown_waits_for_current_delivery_but_claims_no_next_job():
    stop = asyncio.Event()
    queue = SimpleNamespace(
        prepare=AsyncMock(),
        claim=AsyncMock(return_value=object()),
        is_current=AsyncMock(return_value=True),
        finish=AsyncMock(return_value=True),
    )

    async def send(job):
        stop.set()
        return PushResult("sent")

    assert await deliver_notifications(queue, send, lambda: datetime.now(UTC), should_stop=stop.is_set) == 1
    queue.claim.assert_awaited_once()
    queue.finish.assert_awaited_once()


@pytest.mark.asyncio
async def test_worker_stops_without_waiting_the_polling_interval_and_disposes(monkeypatch):
    stop = asyncio.Event()
    states = []

    async def once(**kwargs):
        stop.set()
        return 0

    dispose = AsyncMock()
    monkeypatch.setattr(notification_worker, "run_once", once)
    monkeypatch.setattr(notification_worker, "configure_logging", lambda: None)
    monkeypatch.setattr(notification_worker, "heartbeat", states.append)
    monkeypatch.setattr(notification_worker, "dispose_engine", dispose)
    await asyncio.wait_for(notification_worker.main(stop), timeout=1)
    assert states == [False, True, False]
    dispose.assert_awaited_once()
