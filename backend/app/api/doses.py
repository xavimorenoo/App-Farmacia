from datetime import date

from fastapi import APIRouter, Depends, Header, HTTPException, Query

from app.api.dependencies import current_user
from app.application.treatments.service import TreatmentApplicationService, TreatmentConflictError
from app.repositories.auth_repository import AuthUser
from app.repositories.registry import get_treatment_service
from app.schemas.treatment import Dose, DoseActionRequest


router = APIRouter()


@router.get("", response_model=list[Dose])
async def list_by_date(
    date: date = Query(..., description="Fecha local YYYY-MM-DD."),
    user: AuthUser = Depends(current_user),
    service: TreatmentApplicationService = Depends(get_treatment_service),
) -> list[Dose]:
    values = await service.list_doses_by_date(date, user.id, user.timezone)
    return [Dose.model_validate(item) for item in values]


@router.get("/upcoming", response_model=list[Dose])
async def upcoming(
    limit: int = Query(default=12, ge=1, le=100),
    user: AuthUser = Depends(current_user),
    service: TreatmentApplicationService = Depends(get_treatment_service),
) -> list[Dose]:
    values = await service.list_upcoming_doses(user.id, limit)
    return [Dose.model_validate(item) for item in values]


@router.patch("/{dose_id}/taken", response_model=Dose)
async def taken(
    dose_id: str,
    payload: DoseActionRequest | None = None,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: AuthUser = Depends(current_user),
    service: TreatmentApplicationService = Depends(get_treatment_service),
) -> Dose:
    try:
        action = payload or DoseActionRequest()
        dose = await service.mark_dose(
            dose_id,
            "taken",
            user.id,
            notes=action.notes,
            expected_version=action.expected_version,
            idempotency_key=idempotency_key,
            occurred_at=action.occurred_at,
        )
    except TreatmentConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if dose is None:
        raise HTTPException(status_code=404, detail="Dosis no encontrada.")
    return Dose.model_validate(dose)


@router.patch("/{dose_id}/skipped", response_model=Dose)
async def skipped(
    dose_id: str,
    payload: DoseActionRequest | None = None,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: AuthUser = Depends(current_user),
    service: TreatmentApplicationService = Depends(get_treatment_service),
) -> Dose:
    try:
        action = payload or DoseActionRequest()
        dose = await service.mark_dose(
            dose_id,
            "skipped",
            user.id,
            notes=action.notes,
            expected_version=action.expected_version,
            idempotency_key=idempotency_key,
            occurred_at=action.occurred_at,
        )
    except TreatmentConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if dose is None:
        raise HTTPException(status_code=404, detail="Dosis no encontrada.")
    return Dose.model_validate(dose)


@router.patch("/{dose_id}/pending", response_model=Dose)
async def pending(
    dose_id: str,
    payload: DoseActionRequest | None = None,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: AuthUser = Depends(current_user),
    service: TreatmentApplicationService = Depends(get_treatment_service),
) -> Dose:
    try:
        action = payload or DoseActionRequest()
        dose = await service.mark_dose(
            dose_id,
            "pending",
            user.id,
            notes=action.notes,
            expected_version=action.expected_version,
            idempotency_key=idempotency_key,
            occurred_at=action.occurred_at,
        )
    except TreatmentConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if dose is None:
        raise HTTPException(status_code=404, detail="Dosis no encontrada.")
    return Dose.model_validate(dose)
