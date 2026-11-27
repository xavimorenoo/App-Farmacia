from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.dependencies import current_user
from app.core.config import get_settings
from app.repositories.auth_repository import AuthUser
from app.repositories.push_repository import PushRepository, PushSubscriptionConflict, new_push_subscription
from app.repositories.registry import get_push_repository
from app.schemas.auth import MessageResponse
from app.schemas.push import (
    PushSubscriptionCreate,
    PushSubscriptionDelete,
    PushSubscriptionPublic,
    VapidKeyResponse,
    PushSubscriptionStatus,
)


router = APIRouter()


@router.get("/vapid-public-key", response_model=VapidKeyResponse)
async def vapid_public_key(_user: AuthUser = Depends(current_user)) -> VapidKeyResponse:
    settings = get_settings()
    available = bool(settings.vapid_public_key and settings.vapid_private_key)
    return VapidKeyResponse(public_key=settings.vapid_public_key if available else None, available=available)


@router.post("/subscriptions", response_model=PushSubscriptionPublic, status_code=status.HTTP_201_CREATED)
async def subscribe(
    payload: PushSubscriptionCreate,
    request: Request,
    user: AuthUser = Depends(current_user),
    repository: PushRepository = Depends(get_push_repository),
) -> PushSubscriptionPublic:
    try:
        record = await repository.upsert(
            new_push_subscription(
                user.id,
                str(payload.endpoint),
                payload.keys.p256dh,
                payload.keys.auth,
                request.headers.get("user-agent", "")[:500] or None,
                user.session_id,
            )
        )
    except PushSubscriptionConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return PushSubscriptionPublic(id=record.id, created_at=record.created_at, user_agent=record.user_agent)


@router.post("/subscriptions/status", response_model=PushSubscriptionStatus)
async def subscription_status(
    payload: PushSubscriptionDelete,
    user: AuthUser = Depends(current_user),
    repository: PushRepository = Depends(get_push_repository),
):
    return PushSubscriptionStatus(registered=await repository.is_registered(user.id, str(payload.endpoint)))


@router.delete("/subscriptions", response_model=MessageResponse)
async def unsubscribe(
    payload: PushSubscriptionDelete,
    user: AuthUser = Depends(current_user),
    repository: PushRepository = Depends(get_push_repository),
) -> MessageResponse:
    await repository.delete(user.id, str(payload.endpoint))
    return MessageResponse(message="Suscripcion eliminada.")
