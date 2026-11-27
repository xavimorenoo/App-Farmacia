from __future__ import annotations

import secrets
import asyncio
from uuid import uuid4
from datetime import UTC, datetime, timedelta

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_recovery_codes,
    hash_password,
    verify_password,
)
from app.application.auth.ports import AuthRepository
from app.domain.auth.entities import AuthUser, new_auth_user
from app.schemas.auth import RegisterRequest, TokenResponse, UserPublic


class AuthError(ValueError):
    pass


_DUMMY_HASH = hash_password("not-a-real-account-password")


def public_user(user: AuthUser) -> UserPublic:
    return UserPublic(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        timezone=user.timezone,
        created_at=user.created_at,
    )


async def register_user(payload: RegisterRequest, repository: AuthRepository) -> tuple[TokenResponse, str]:
    async with repository.atomic() as repository:
        if not get_settings().registration_enabled:
            raise AuthError("El registro de usuarios esta desactivado.")
        user = new_auth_user(
            email=str(payload.email),
            display_name=payload.display_name,
            password_hash=await asyncio.to_thread(hash_password, payload.password),
            timezone=payload.timezone,
        )
        try:
            await repository.create_user(user)
        except ValueError as exc:
            raise AuthError(str(exc)) from exc

        recovery_codes = generate_recovery_codes()
        await repository.replace_recovery_codes(user.id, recovery_codes)
        response, refresh_token = await _issue_tokens(user, repository)
        return response.model_copy(update={"recovery_codes": recovery_codes}), refresh_token


async def login_user(email: str, password: str, repository: AuthRepository) -> tuple[TokenResponse, str]:
    async with repository.atomic() as repository:
        user = await repository.get_user_by_email(email.strip().casefold())
        verified = await asyncio.to_thread(verify_password, password, user.password_hash if user else _DUMMY_HASH)
        if user is None or not user.is_active or not verified:
            raise AuthError("Correo o contrasena incorrectos.")
        return await _issue_tokens(user, repository)


async def refresh_access(refresh_token: str, repository: AuthRepository) -> tuple[TokenResponse, str]:
    async with repository.atomic() as repository:
        try:
            payload = decode_token(refresh_token, "refresh")
        except ValueError as exc:
            raise AuthError(str(exc)) from exc
        user_id = str(payload["sub"])
        user = await repository.get_user(user_id)
        if user is None or not user.is_active:
            raise AuthError("Usuario no disponible.")
        session_id = payload.get("sid")
        if not isinstance(session_id, str) or not isinstance(payload.get("jti"), str):
            raise AuthError("La sesion ya no es valida. Inicia sesion de nuevo.")
        token, jti, _ = create_refresh_token(user.id, session_id, datetime.fromtimestamp(payload["exp"], UTC))
        if not await repository.rotate_session(user.id, session_id, payload["jti"], jti):
            raise AuthError("La sesion ya no es valida.")
        return TokenResponse(
            access_token=create_access_token(user.id, user.email, user.role, session_id), user=public_user(user)
        ), token


async def recover_account(
    email: str,
    recovery_code: str,
    new_password: str,
    repository: AuthRepository,
) -> None:
    async with repository.atomic() as repository:
        user = await repository.get_user_by_email(email.strip().casefold())
        if user is None or not user.is_active or not await repository.consume_recovery_code(user.id, recovery_code):
            raise AuthError("Codigo de recuperacion no valido.")
        await repository.update_password(user.id, await asyncio.to_thread(hash_password, new_password))
        await repository.revoke_user_sessions(user.id)
        await repository.replace_recovery_codes(user.id, [])


async def create_password_reset(
    email: str,
    repository: AuthRepository,
) -> tuple[AuthUser, str] | None:
    async with repository.atomic() as repository:
        user = await repository.get_user_by_email(email.strip().casefold())
        if user is None or not user.is_active:
            return None
        code = f"{secrets.randbelow(1_000_000):06d}"
        await repository.save_password_reset_code(
            user.id,
            code,
            datetime.now(UTC) + timedelta(minutes=15),
        )
        return user, code


async def confirm_password_reset(
    email: str,
    code: str,
    new_password: str,
    repository: AuthRepository,
) -> None:
    async with repository.atomic() as repository:
        user = await repository.get_user_by_email(email.strip().casefold())
        if (
            user is None
            or not user.is_active
            or not await repository.consume_password_reset_code(user.id, code.strip())
        ):
            raise AuthError("El codigo no es valido o ha caducado.")
        await repository.update_password(user.id, await asyncio.to_thread(hash_password, new_password))
        await repository.revoke_user_sessions(user.id)
        await repository.replace_recovery_codes(user.id, [])


async def regenerate_recovery_codes(user: AuthUser, repository: AuthRepository, password: str) -> list[str]:
    async with repository.atomic() as repository:
        await reauthenticate(user.id, password, repository)
        codes = generate_recovery_codes()
        await repository.replace_recovery_codes(user.id, codes)
        return codes


async def _issue_tokens(user: AuthUser, repository: AuthRepository) -> tuple[TokenResponse, str]:
    session_id = str(uuid4())
    access_token = create_access_token(user.id, user.email, user.role, session_id)
    refresh_token, jti, expires_at = create_refresh_token(user.id, session_id)
    await repository.save_refresh_session(user.id, jti, expires_at, session_id)
    return TokenResponse(access_token=access_token, user=public_user(user)), refresh_token


async def reauthenticate(user_id: str, password: str, repository: AuthRepository) -> AuthUser:
    user = await repository.get_user(user_id)
    verified = await asyncio.to_thread(verify_password, password, user.password_hash if user else _DUMMY_HASH)
    if not user or not user.is_active or not verified:
        raise AuthError("Contrasena incorrecta.")
    return user


async def delete_account(user_id: str, password: str, repository: AuthRepository) -> None:
    async with repository.atomic() as repository:
        await reauthenticate(user_id, password, repository)
        await repository.delete_user(user_id)


async def logout_sessions(repository: AuthRepository, refresh_token: str | None, access_token: str | None) -> None:
    sessions = set()
    for token, kind in [(refresh_token, "refresh"), (access_token, "access")]:
        if not token:
            continue
        try:
            claims = decode_token(token, kind)
        except ValueError:
            continue
        if isinstance(claims.get("sid"), str):
            sessions.add((claims["sub"], claims["sid"]))
    async with repository.atomic() as transaction:
        for user_id, session_id in sorted(sessions):
            await transaction.get_user(user_id)
            await transaction.revoke_session(user_id, session_id)
