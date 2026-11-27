from __future__ import annotations
from dataclasses import replace

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import TokenError, decode_token
from app.core.config import get_settings
from app.repositories.auth_repository import new_auth_user
from app.repositories.auth_repository import AuthRepository, AuthUser
from app.repositories.registry import get_auth_repository


bearer_scheme = HTTPBearer(auto_error=False)


async def current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    repository: AuthRepository = Depends(get_auth_repository),
) -> AuthUser:
    if credentials is None:
        settings = get_settings()
        if settings.is_test and settings.allow_in_memory_repository and not settings.database_url:
            test_user = await repository.get_user("legacy-test-user")
            if test_user is None:
                test_user = new_auth_user(
                    "test-user@app.local",
                    "Test User",
                    "not-used-in-tests",
                    "Europe/Madrid",
                )
                test_user = AuthUser(**{**test_user.__dict__, "id": "legacy-test-user"})
                await repository.create_user(test_user)
            return test_user
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Debes iniciar sesion.")
    try:
        payload = decode_token(credentials.credentials, "access")
    except TokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    user = await repository.get_user(str(payload["sub"]))
    session_id = payload.get("sid")
    if (
        user is None
        or not user.is_active
        or not isinstance(session_id, str)
        or not await repository.session_active(user.id, session_id)
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuario no disponible.")
    request.state.session_id = session_id
    return replace(user, session_id=session_id)


async def current_admin(user: AuthUser = Depends(current_user)) -> AuthUser:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Se requiere rol administrador.")
    return user
