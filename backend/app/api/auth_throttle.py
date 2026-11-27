import hashlib
import hmac
import time

from fastapi import HTTPException, Request
from pydantic import EmailStr, TypeAdapter, ValidationError

from app.application.auth.rate_limit import AttemptBudget
from app.core.config import get_settings
from app.db.session import get_session_factory
from app.infrastructure.persistence.memory.auth_throttle import InMemoryAuthThrottle
from app.infrastructure.persistence.sqlalchemy.auth_throttle import SqlAlchemyAuthThrottle

memory_throttle = InMemoryAuthThrottle()
email_adapter = TypeAdapter(EmailStr)


async def throttle_auth(request: Request) -> None:
    if request.method == "GET":
        return
    path = request.url.path
    scope = "session" if path.endswith(("/refresh", "/logout")) else "credentials"
    now = int(time.time())
    settings = get_settings()

    def budget(identifier, period, limit, category):
        key = hmac.new(settings.jwt_secret.encode(), f"{category}:{identifier}".encode(), hashlib.sha256).hexdigest()
        bucket = now // period
        return AttemptBudget(key, bucket, (bucket + 1) * period, limit)

    # Never trust a client-supplied X-Forwarded-For here. Configure trusted proxy hops separately.
    host = request.client.host if request.client else "unknown"
    budgets = [budget(host, 60, 120 if scope == "session" else 12, scope)]
    try:
        body = await request.json()
    except ValueError:
        body = {}
    email = body.get("email") if isinstance(body, dict) else None
    if isinstance(email, str):
        try:
            email = str(email_adapter.validate_python(email)).casefold()
        except ValidationError:
            email = None
    if email:
        recovery = path.endswith(("/recover", "/password-reset/confirm", "/password-reset/request"))
        budgets.append(
            budget(
                email.strip().casefold(),
                900 if recovery else 60,
                5 if recovery else 12,
                "recovery" if recovery else "login",
            )
        )
    sessions = get_session_factory()
    throttle = SqlAlchemyAuthThrottle(sessions) if sessions else memory_throttle
    if not await throttle.allow(budgets):
        raise HTTPException(
            429, "Demasiados intentos. Espera antes de volver a intentarlo.", headers={"Retry-After": "60"}
        )
