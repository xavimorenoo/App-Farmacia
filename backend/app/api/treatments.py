from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.api.dependencies import current_user
from app.application.treatments.service import (
    TreatmentApplicationService,
    TreatmentConflictError,
    TreatmentInput,
    TreatmentValidationError,
)
from app.repositories.auth_repository import AuthUser
from app.repositories.registry import get_prescription_repository, get_treatment_service
from app.repositories.prescriptions_repository import PrescriptionRepository
from app.domain.treatments.entities import TreatmentSource
from app.schemas.treatment import Treatment, TreatmentCreate, TreatmentPatch, TreatmentWithDoses, Dose


router = APIRouter()


@router.post("", response_model=TreatmentWithDoses, status_code=status.HTTP_201_CREATED)
async def create(
    payload: TreatmentCreate,
    user: AuthUser = Depends(current_user),
    service: TreatmentApplicationService = Depends(get_treatment_service),
    prescriptions: PrescriptionRepository = Depends(get_prescription_repository),
) -> TreatmentWithDoses:
    if payload.source == TreatmentSource.ocr or payload.prescription_draft_id:
        if not payload.prescription_draft_id or not await prescriptions.is_confirmed(
            user.id, payload.prescription_draft_id
        ):
            raise HTTPException(
                status_code=422, detail="Para crear este tratamiento debes confirmar antes tu receta revisada."
            )
    try:
        result = await service.create_treatment(
            TreatmentInput(**payload.model_dump(exclude={"prescription_draft_id"})), user.id
        )
        return _with_doses(result)
    except TreatmentValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except TreatmentConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("", response_model=list[Treatment])
async def list_all(
    user: AuthUser = Depends(current_user),
    service: TreatmentApplicationService = Depends(get_treatment_service),
) -> list[Treatment]:
    return [Treatment.model_validate(item) for item in await service.list_treatments(user.id)]


@router.get("/{treatment_id}", response_model=Treatment)
async def get_one(
    treatment_id: str,
    user: AuthUser = Depends(current_user),
    service: TreatmentApplicationService = Depends(get_treatment_service),
) -> Treatment:
    treatment = await service.get_treatment(treatment_id, user.id)
    if treatment is None:
        raise HTTPException(status_code=404, detail="Tratamiento no encontrado.")
    return Treatment.model_validate(treatment)


@router.patch("/{treatment_id}", response_model=TreatmentWithDoses)
async def patch_one(
    treatment_id: str,
    payload: TreatmentPatch,
    user: AuthUser = Depends(current_user),
    service: TreatmentApplicationService = Depends(get_treatment_service),
) -> TreatmentWithDoses:
    try:
        changes = payload.model_dump(exclude_unset=True)
        expected_version = changes.pop("expected_version", None)
        result = await service.update_treatment(treatment_id, changes, user.id, expected_version)
    except TreatmentValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except TreatmentConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Tratamiento no encontrado.")
    return _with_doses(result)


@router.delete("/{treatment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_one(
    treatment_id: str,
    expected_version: int | None = Query(default=None, ge=1),
    user: AuthUser = Depends(current_user),
    service: TreatmentApplicationService = Depends(get_treatment_service),
) -> Response:
    try:
        deleted = await service.delete_treatment(treatment_id, user.id, expected_version)
    except TreatmentConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Tratamiento no encontrado.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _with_doses(result) -> TreatmentWithDoses:
    return TreatmentWithDoses(
        treatment=Treatment.model_validate(result.treatment),
        doses=[Dose.model_validate(item) for item in result.doses],
    )
