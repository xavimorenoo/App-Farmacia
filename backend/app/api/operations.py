import asyncio
import logging
import time
from contextlib import suppress
from uuid import uuid4

import asyncpg
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.observability import request_id
from app.db.session import get_engine
from app.infrastructure.operations.migrations import expected_revision


router = APIRouter()
logger = logging.getLogger(__name__)
MAX_JSON_BYTES = 256 * 1024
MAX_MULTIPART_BYTES = 12 * 1024 * 1024


async def database_ready(engine=None):
    connection = None
    try:
        engine = engine if engine is not None else get_engine()
        if engine is None:
            return False
        async with asyncio.timeout(3):
            connection = await asyncpg.connect(
                engine.url.set(drivername="postgresql").render_as_string(hide_password=False),
                timeout=1,
                command_timeout=1,
                statement_cache_size=0,
                server_settings={"application_name": "app-medica-readiness", "statement_timeout": "1000"},
            )
            await connection.execute("SELECT 1")
            revisions = [
                row["version_num"] for row in await connection.fetch("SELECT version_num FROM alembic_version")
            ]
            return revisions == [expected_revision()]
    except Exception:
        return False
    finally:
        if connection is not None:
            # A health probe must not wait for rollback/close on an unresponsive server.
            connection.terminate()


@router.get("/live", include_in_schema=False)
async def live():
    return {"status": "ok"}


@router.get("/ready", include_in_schema=False)
async def ready():
    available = await database_ready()
    return JSONResponse({"status": "ready" if available else "not_ready"}, status_code=200 if available else 503)


class RequestOperations:
    def __init__(self, app, *, body_timeout=30):
        self.app, self.body_timeout = app, body_timeout

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        token = request_id.set(str(uuid4()))
        started, status, response_started, response_complete = time.monotonic(), 500, False, False

        async def safe_send(message):
            nonlocal status, response_started, response_complete
            if message["type"] == "http.response.start":
                response_started = True
                status = message["status"]
                headers = [(key, value) for key, value in message.get("headers", []) if key.lower() != b"x-request-id"]
                headers.extend([(b"x-request-id", request_id.get().encode()), (b"x-content-type-options", b"nosniff")])
                if scope["path"].startswith(("/api/", "/health/")):
                    headers = [(key, value) for key, value in headers if key.lower() != b"cache-control"]
                    headers.append((b"cache-control", b"no-store"))
                message = {**message, "headers": headers}
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                response_complete = True
            await send(message)

        async def reject(code, message):
            await JSONResponse({"detail": message}, status_code=code)(scope, receive, safe_send)

        try:
            if (scope["path"].startswith("/api/") or scope["path"] == "/mcp") and scope["method"] in {
                "POST",
                "PATCH",
                "PUT",
                "DELETE",
            }:
                headers = dict(scope.get("headers", []))
                multipart = scope["path"] == "/api/recetas/ocr" and headers.get(b"content-type", b"").startswith(
                    b"multipart/form-data"
                )
                limit = MAX_MULTIPART_BYTES if multipart else MAX_JSON_BYTES
                try:
                    length = int(headers.get(b"content-length", b"0"))
                    if length < 0:
                        raise ValueError
                except ValueError:
                    return await reject(400, "Longitud de solicitud no valida.")
                if length > limit:
                    return await reject(413, "La solicitud supera el tamano permitido.")
                body = bytearray()
                try:
                    async with asyncio.timeout(self.body_timeout):
                        while True:
                            message = await receive()
                            if message["type"] == "http.disconnect":
                                status = 499
                                return
                            chunk = message.get("body", b"")
                            if len(body) + len(chunk) > limit:
                                return await reject(413, "La solicitud supera el tamano permitido.")
                            body.extend(chunk)
                            if not message.get("more_body", False):
                                break
                except TimeoutError:
                    return await reject(408, "Tiempo de subida agotado.")
                delivered = False

                async def replay():
                    nonlocal delivered
                    if not delivered:
                        delivered = True
                        return {"type": "http.request", "body": bytes(body), "more_body": False}
                    return await receive()

                await self.app(scope, replay, safe_send)
            else:
                await self.app(scope, receive, safe_send)
        except asyncio.CancelledError:
            status = 499
            raise
        except Exception as error:
            logger.error("request_failed", extra={"event": "request_failed", "error_kind": type(error).__name__})
            with suppress(OSError, RuntimeError):
                if not response_started:
                    await reject(500, "No se pudo completar la operacion.")
                elif not response_complete:
                    await safe_send({"type": "http.response.body", "body": b"", "more_body": False})
        finally:
            if not scope["path"].startswith(("/health/", "/api/health")):
                route = getattr(scope.get("route"), "path", "<unmatched>")
                method = (
                    scope["method"]
                    if scope["method"] in {"GET", "POST", "PATCH", "PUT", "DELETE", "HEAD", "OPTIONS"}
                    else "OTHER"
                )
                logger.info(
                    "request_completed",
                    extra={
                        "event": "request_completed",
                        "method": method,
                        "route": route,
                        "status_code": status,
                        "duration_ms": round((time.monotonic() - started) * 1000),
                    },
                )
            request_id.reset(token)
