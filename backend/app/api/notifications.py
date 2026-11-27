from uuid import UUID

from fastapi import APIRouter, Body, Depends, Header, HTTPException

from app.api.dependencies import current_user
from app.application.treatments.service import (
    TreatmentApplicationService,
    TreatmentConflictError,
    TreatmentValidationError,
)
from app.domain.notifications.policy import LEGACY_DEVICE
from app.repositories.auth_repository import AuthUser
from app.repositories.registry import get_treatment_service
from app.schemas.treatment import Dose, NotificationPreferences, NotificationPreferencesPatch
from app.schemas.push import NotificationAck, NotificationClaimResponse


router = APIRouter()


@router.get("/preferences", response_model=NotificationPreferences)
async def preferences(
    user: AuthUser = Depends(current_user),
    service: TreatmentApplicationService = Depends(get_treatment_service),
) -> NotificationPreferences:
    value = await service.get_notification_preferences(user.id, user.timezone)
    return NotificationPreferences.model_validate(value)


@router.patch("/preferences", response_model=NotificationPreferences)
async def patch_preferences(
    payload: NotificationPreferencesPatch,
    user: AuthUser = Depends(current_user),
    service: TreatmentApplicationService = Depends(get_treatment_service),
) -> NotificationPreferences:
    try:
        value = await service.update_notification_preferences(
            payload.model_dump(exclude_unset=True), user.id, user.timezone
        )
    except TreatmentValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return NotificationPreferences.model_validate(value)


@router.get("/due", response_model=list[Dose])
async def due(
    device_id: UUID | None = Header(default=None, alias="X-Notification-Device"),
    user: AuthUser = Depends(current_user),
    service: TreatmentApplicationService = Depends(get_treatment_service),
) -> list[Dose]:
    values = await service.list_due_notifications(
        user.id, user.timezone, str(device_id) if device_id else LEGACY_DEVICE
    )
    return [Dose.model_validate(item) for item in values]


@router.patch("/{dose_id}/sent", response_model=Dose)
async def sent(
    dose_id: str,
    payload: NotificationAck | None = Body(default=None),
    device_id: UUID | None = Header(default=None, alias="X-Notification-Device"),
    user: AuthUser = Depends(current_user),
    service: TreatmentApplicationService = Depends(get_treatment_service),
) -> Dose:
    try:
        dose = await service.mark_notification_sent(
            dose_id, user.id, str(device_id) if device_id else LEGACY_DEVICE, payload.claim_token if payload else None
        )
    except TreatmentConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if dose is None:
        raise HTTPException(status_code=404, detail="Dosis no encontrada.")
    return Dose.model_validate(dose)


@router.post("/{dose_id}/claim", response_model=NotificationClaimResponse)
async def claim(
    dose_id: str,
    device_id: UUID = Header(alias="X-Notification-Device"),
    user: AuthUser = Depends(current_user),
    service: TreatmentApplicationService = Depends(get_treatment_service),
):
    try:
        token = await service.claim_local_notification(dose_id, user.id, user.timezone, str(device_id))
    except TreatmentConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if token is None:
        raise HTTPException(status_code=404, detail="Dosis no encontrada.")
    return NotificationClaimResponse(claim_token=token)
