from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from app.api.dependencies import current_user
from app.repositories.auth_repository import AuthUser
from app.repositories.prescriptions_repository import PrescriptionConflictError, PrescriptionRepository
from app.repositories.registry import get_prescription_repository
from app.schemas.receta import (
    PrescriptionConfirmRequest,
    PrescriptionConfirmResponse,
    PrescriptionManualDraftRequest,
    PrescriptionOcrDraft,
    PrescriptionSourceType,
)
from app.services.ocr_service import MAX_UPLOAD_BYTES, OcrServiceBusyError, OcrServiceError, process_prescription_upload
from uuid import uuid4


router = APIRouter()


@router.post("/ocr", response_model=PrescriptionOcrDraft)
async def ocr_receta(
    file: Annotated[UploadFile, File(description="Imagen o PDF de receta medica.")],
    source_type: Annotated[PrescriptionSourceType | None, Form()] = None,
    rotation_degrees: Annotated[int, Form(ge=0, le=270)] = 0,
    user: AuthUser = Depends(current_user),
    repository: PrescriptionRepository = Depends(get_prescription_repository),
) -> PrescriptionOcrDraft:
    try:
        content = await file.read(MAX_UPLOAD_BYTES + 1)
        if not content:
            raise HTTPException(status_code=422, detail="El archivo de receta esta vacio.")
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="La receta no puede superar 10 MB.")
        return await process_prescription_upload(
            content, file.content_type, user.id, repository, source_type, rotation_degrees=rotation_degrees
        )
    except OcrServiceBusyError as exc:
        raise HTTPException(status_code=429, detail=str(exc), headers={"Retry-After": "5"}) from exc
    except OcrServiceError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    finally:
        await file.close()


@router.post("/{draft_id}/confirmar", response_model=PrescriptionConfirmResponse)
async def confirmar_receta(
    draft_id: str,
    payload: PrescriptionConfirmRequest,
    user: AuthUser = Depends(current_user),
    repository: PrescriptionRepository = Depends(get_prescription_repository),
) -> PrescriptionConfirmResponse:
    if not payload.items:
        raise HTTPException(status_code=422, detail="Debes confirmar al menos un medicamento.")

    try:
        confirmed = await repository.confirm_draft(user.id, draft_id, payload.items)
    except PrescriptionConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if confirmed is None:
        raise HTTPException(
            status_code=404, detail="Borrador de receta no disponible o caducado. Procesa la receta de nuevo."
        )

    return confirmed


@router.post("/manual", response_model=PrescriptionOcrDraft, status_code=status.HTTP_201_CREATED)
async def crear_borrador_manual(
    payload: PrescriptionManualDraftRequest,
    user: AuthUser = Depends(current_user),
    repository: PrescriptionRepository = Depends(get_prescription_repository),
) -> PrescriptionOcrDraft:
    draft = PrescriptionOcrDraft(
        draft_id=str(uuid4()),
        source_type=PrescriptionSourceType.manual,
        ocr_text="",
        items=payload.items,
        confidence=1,
        warnings=["Datos introducidos manualmente. Revisa la pauta antes de confirmar."],
    )
    return await repository.save_draft(user.id, draft)
