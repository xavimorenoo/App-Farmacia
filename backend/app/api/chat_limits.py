import hashlib
import hmac
import time
from contextlib import asynccontextmanager

from fastapi import HTTPException

from app.api.auth_throttle import memory_throttle
from app.application.auth.rate_limit import AttemptBudget
from app.core.config import get_settings
from app.db.session import get_session_factory
from app.infrastructure.persistence.sqlalchemy.auth_throttle import SqlAlchemyAuthThrottle


_active: set[str] = set()


async def admit_chat(user):
    key = hmac.new(get_settings().jwt_secret.encode(), f"assistant:{user.id}".encode(), hashlib.sha256).hexdigest()
    now = int(time.time())
    sessions = get_session_factory()
    throttle = SqlAlchemyAuthThrottle(sessions) if sessions else memory_throttle
    if not await throttle.allow([AttemptBudget(key, now // 60, (now // 60 + 1) * 60, 6)]):
        raise HTTPException(429, "Espera un minuto antes de enviar mas consultas.", headers={"Retry-After": "60"})
    if user.id in _active or len(_active) >= 2:
        raise HTTPException(
            429, "El asistente esta ocupado. Espera a que termine la consulta.", headers={"Retry-After": "5"}
        )


@asynccontextmanager
async def chat_slot(user):
    # Process-local concurrency; the minute budget is shared in PostgreSQL.
    if user.id in _active or len(_active) >= 2:
        raise HTTPException(429, "El asistente esta ocupado.")
    _active.add(user.id)
    try:
        yield
    finally:
        _active.discard(user.id)
