from __future__ import annotations

import logging

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status

from app.api.dependencies import current_admin, current_user
from app.api.auth_throttle import memory_throttle, throttle_auth
from app.core.config import get_settings
from app.repositories.auth_repository import AuthRepository, AuthUser
from app.repositories.registry import get_auth_repository
from app.schemas.auth import (
    AdminResetRequest,
    LoginRequest,
    MessageResponse,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    PasswordConfirmation,
    RecoveryCodesResponse,
    RecoveryRequest,
    RegisterRequest,
    TokenResponse,
    UserPublic,
)
from app.services.auth_service import (
    AuthError,
    confirm_password_reset,
    create_password_reset,
    login_user,
    logout_sessions,
    public_user,
    recover_account,
    refresh_access,
    regenerate_recovery_codes,
    register_user,
    reauthenticate,
)
from app.services.email_service import (
    EmailDeliveryError,
    email_delivery_configured,
    send_password_reset_email,
)


router = APIRouter(dependencies=[Depends(throttle_auth)])
_attempts = memory_throttle.buckets
logger = logging.getLogger(__name__)


def _set_refresh_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        "app_medica_refresh",
        token,
        max_age=settings.refresh_token_days * 24 * 60 * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/api/auth",
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    repository: AuthRepository = Depends(get_auth_repository),
) -> TokenResponse:
    try:
        result, refresh_token = await register_user(payload, repository)
    except AuthError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    _set_refresh_cookie(response, refresh_token)
    return result


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    repository: AuthRepository = Depends(get_auth_repository),
) -> TokenResponse:
    try:
        result, refresh_token = await login_user(str(payload.email), payload.password, repository)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    _set_refresh_cookie(response, refresh_token)
    return result


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    response: Response,
    app_medica_refresh: str | None = Cookie(default=None),
    repository: AuthRepository = Depends(get_auth_repository),
) -> TokenResponse:
    if not app_medica_refresh:
        raise HTTPException(status_code=401, detail="No hay una sesion renovable.")
    try:
        result, refresh_token = await refresh_access(app_medica_refresh, repository)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    _set_refresh_cookie(response, refresh_token)
    return result


@router.post("/logout", response_model=MessageResponse)
async def logout(
    request: Request,
    response: Response,
    app_medica_refresh: str | None = Cookie(default=None),
    repository: AuthRepository = Depends(get_auth_repository),
) -> MessageResponse:
    authorization = request.headers.get("authorization", "").split(" ", 1)
    access_token = authorization[1] if len(authorization) == 2 and authorization[0].lower() == "bearer" else None
    await logout_sessions(repository, app_medica_refresh, access_token)
    response.delete_cookie(
        "app_medica_refresh", path="/api/auth", secure=get_settings().cookie_secure, httponly=True, samesite="strict"
    )
    return MessageResponse(message="Sesion cerrada.")


@router.get("/me", response_model=UserPublic)
async def me(user: AuthUser = Depends(current_user)) -> UserPublic:
    return public_user(user)


@router.post("/recover", response_model=MessageResponse)
async def recover(
    payload: RecoveryRequest,
    request: Request,
    repository: AuthRepository = Depends(get_auth_repository),
) -> MessageResponse:
    try:
        await recover_account(str(payload.email), payload.recovery_code, payload.new_password, repository)
    except AuthError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return MessageResponse(message="Contrasena actualizada. Inicia sesion de nuevo.")


@router.post(
    "/password-reset/request",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def password_reset_request(
    payload: PasswordResetRequest,
    request: Request,
    repository: AuthRepository = Depends(get_auth_repository),
) -> MessageResponse:
    if not email_delivery_configured():
        raise HTTPException(
            status_code=503,
            detail="La recuperacion por correo no esta configurada todavia.",
        )
    reset = await create_password_reset(str(payload.email), repository)
    if reset:
        user, code = reset
        try:
            await send_password_reset_email(user.email, user.display_name, code)
        except EmailDeliveryError:
            logger.warning("password_reset_delivery_failed")
    return MessageResponse(message="Si existe una cuenta con ese correo, recibiras un codigo en unos minutos.")


@router.post("/password-reset/confirm", response_model=MessageResponse)
async def password_reset_confirm(
    payload: PasswordResetConfirmRequest,
    request: Request,
    repository: AuthRepository = Depends(get_auth_repository),
) -> MessageResponse:
    try:
        await confirm_password_reset(
            str(payload.email),
            payload.code,
            payload.new_password,
            repository,
        )
    except AuthError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return MessageResponse(message="Contrasena actualizada. Ya puedes iniciar sesion.")


@router.post("/recovery-codes", response_model=RecoveryCodesResponse)
async def recovery_codes(
    payload: PasswordConfirmation,
    user: AuthUser = Depends(current_user),
    repository: AuthRepository = Depends(get_auth_repository),
) -> RecoveryCodesResponse:
    try:
        codes = await regenerate_recovery_codes(user, repository, payload.password)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    return RecoveryCodesResponse(recovery_codes=codes)


@router.post("/admin/users/{user_id}/reset", response_model=MessageResponse)
async def admin_reset(
    user_id: str,
    payload: AdminResetRequest,
    admin: AuthUser = Depends(current_admin),
    repository: AuthRepository = Depends(get_auth_repository),
) -> MessageResponse:
    try:
        await reauthenticate(admin.id, payload.password, repository)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    if not email_delivery_configured():
        raise HTTPException(status_code=503, detail="La recuperacion por correo no esta configurada.")
    target = await repository.get_user(user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    reset = await create_password_reset(target.email, repository)
    if reset:
        owner, code = reset
        try:
            await send_password_reset_email(owner.email, owner.display_name, code)
        except EmailDeliveryError:
            logger.warning("password_reset_delivery_failed")
    return MessageResponse(message="Recuperacion iniciada para el titular de la cuenta.")
