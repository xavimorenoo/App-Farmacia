from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.api.dependencies import current_user
from app.api.auth_throttle import throttle_auth
from app.repositories.auth_repository import AuthRepository, AuthUser
from app.repositories.privacy_repository import PrivacyRepository
from app.repositories.registry import get_auth_repository, get_privacy_repository
from app.core.config import get_settings
from app.services.auth_service import AuthError, delete_account
from app.schemas.privacy import (
    DataDeletionRequest,
    PrivacyPreferences,
    PrivacyPreferencesPatch,
    AccountDeletion,
)


router = APIRouter()


@router.delete("/account", status_code=204, dependencies=[Depends(throttle_auth)])
async def erase_account(
    payload: AccountDeletion,
    user: AuthUser = Depends(current_user),
    repository: AuthRepository = Depends(get_auth_repository),
) -> Response:
    try:
        await delete_account(user.id, payload.password, repository)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    response = Response(status_code=204)
    response.delete_cookie(
        "app_medica_refresh", path="/api/auth", secure=get_settings().cookie_secure, httponly=True, samesite="strict"
    )
    return response


@router.get("/preferences", response_model=PrivacyPreferences)
async def preferences(
    user: AuthUser = Depends(current_user),
    repository: PrivacyRepository = Depends(get_privacy_repository),
) -> PrivacyPreferences:
    return await repository.get_preferences(user.id)


@router.patch("/preferences", response_model=PrivacyPreferences)
async def update_preferences(
    _payload: PrivacyPreferencesPatch,
    user: AuthUser = Depends(current_user),
    repository: PrivacyRepository = Depends(get_privacy_repository),
) -> PrivacyPreferences:
    return await repository.save_preferences(
        user.id,
        PrivacyPreferences(updated_at=datetime.now(UTC)),
    )


@router.get("/deletion-request", response_model=DataDeletionRequest | None)
async def deletion_request(
    user: AuthUser = Depends(current_user),
    repository: PrivacyRepository = Depends(get_privacy_repository),
) -> DataDeletionRequest | Response:
    value = await repository.get_deletion_request(user.id)
    if value is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return value


@router.post(
    "/deletion-request",
    response_model=DataDeletionRequest,
    status_code=status.HTTP_201_CREATED,
)
async def request_deletion(
    user: AuthUser = Depends(current_user),
    repository: PrivacyRepository = Depends(get_privacy_repository),
) -> DataDeletionRequest:
    return await repository.create_deletion_request(user.id)
