from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings


password_hash = PasswordHash.recommended()


class TokenError(ValueError):
    pass


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, encoded: str) -> bool:
    return password_hash.verify(password, encoded)


def hash_secret(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hash_password_reset_code(code: str) -> str:
    return hmac.new(
        get_settings().jwt_secret.encode("utf-8"),
        code.strip().encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def create_access_token(user_id: str, email: str, role: str, session_id: str | None = None) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": user_id,
        "sid": session_id,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def create_refresh_token(
    user_id: str, session_id: str | None = None, expires_at: datetime | None = None
) -> tuple[str, str, datetime]:
    settings = get_settings()
    now = datetime.now(UTC)
    jti = secrets.token_urlsafe(32)
    expires_at = expires_at or now + timedelta(days=settings.refresh_token_days)
    payload = {"sub": user_id, "sid": session_id, "jti": jti, "type": "refresh", "iat": now, "exp": expires_at}
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256"), jti, expires_at


def decode_token(token: str, expected_type: str) -> dict:
    try:
        payload = jwt.decode(
            token, get_settings().jwt_secret, algorithms=["HS256"], options={"require": ["sub", "type", "iat", "exp"]}
        )
    except jwt.PyJWTError as exc:
        raise TokenError("Token no valido o caducado.") from exc
    if payload.get("type") != expected_type or not isinstance(payload.get("sub"), str):
        raise TokenError("Tipo de token no valido.")
    return payload


def generate_recovery_codes(count: int = 8) -> list[str]:
    return [f"{secrets.token_hex(3).upper()}-{secrets.token_hex(3).upper()}" for _ in range(count)]


def validate_security_configuration(settings, origins):
    if not 1 <= settings.access_token_minutes <= 60 or not 1 <= settings.refresh_token_days <= 90:
        raise RuntimeError("ACCESS_TOKEN_MINUTES o REFRESH_TOKEN_DAYS fuera del rango permitido.")
    if settings.app_env == "production":
        if len(settings.jwt_secret) < 32 or settings.jwt_secret.startswith(
            ("development-", "replace-", "change-me", "changeme")
        ):
            raise RuntimeError("Configura JWT_SECRET privado de al menos 32 caracteres.")
        if settings.allow_in_memory_repository or settings.auto_create_tables:
            raise RuntimeError("Produccion requiere PostgreSQL y migraciones, no memoria/create_all.")
        if not origins or any(origin == "*" or urlsplit(origin).scheme not in ("http", "https") for origin in origins):
            raise RuntimeError("FRONTEND_ORIGIN debe contener origenes explicitos.")
        local = all(urlsplit(origin).hostname in ("localhost", "127.0.0.1", "::1") for origin in origins)
        if not local and (not settings.cookie_secure or any(urlsplit(origin).scheme != "https" for origin in origins)):
            raise RuntimeError("Fuera de localhost se requiere HTTPS y COOKIE_SECURE=true.")
        if settings.smtp_username and not (settings.smtp_starttls or settings.smtp_use_ssl):
            raise RuntimeError("La autenticacion SMTP requiere TLS.")
