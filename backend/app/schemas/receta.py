from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class PrescriptionSourceType(StrEnum):
    image = "image"
    pdf = "pdf"
    camera = "camera"
    manual = "manual"


class ManualReviewStatus(StrEnum):
    draft = "draft"
    confirmed = "confirmed"


class PrescriptionItemDraft(BaseModel):
    nombre_medicamento: str | None = Field(default=None, max_length=300)
    dosis: str | None = Field(default=None, max_length=300)
    frecuencia: str | None = Field(default=None, max_length=300)
    duracion: str | None = Field(default=None, max_length=300)
    instrucciones: str | None = Field(default=None, max_length=5000)
    confidence: float = Field(ge=0, le=1)


class PrescriptionOcrDraft(BaseModel):
    draft_id: str
    source_type: PrescriptionSourceType
    ocr_text: str
    items: list[PrescriptionItemDraft]
    confidence: float = Field(ge=0, le=1)
    manual_review_status: ManualReviewStatus = ManualReviewStatus.draft
    warnings: list[str] = Field(default_factory=list)


class PrescriptionConfirmRequest(BaseModel):
    items: list["PrescriptionConfirmedItem"] = Field(min_length=1, max_length=20)
    review_confirmed: Literal[True]


class PrescriptionConfirmedItem(PrescriptionItemDraft):
    nombre_medicamento: str = Field(min_length=1, max_length=300)
    dosis: str = Field(min_length=1, max_length=300)
    frecuencia: str | None = Field(default=None, max_length=300)
    duracion: str | None = Field(default=None, max_length=300)
    instrucciones: str | None = Field(default=None, max_length=5000)

    @field_validator("nombre_medicamento", "dosis", "frecuencia", "duracion", "instrucciones", mode="before")
    @classmethod
    def trim_fields(cls, value):
        return value.strip() if isinstance(value, str) else value


class PrescriptionConfirmResponse(BaseModel):
    scan_id: str
    draft_id: str
    items: list[PrescriptionItemDraft]
    manual_review_status: ManualReviewStatus = ManualReviewStatus.confirmed


class PrescriptionManualDraftRequest(BaseModel):
    items: list[PrescriptionItemDraft] = Field(min_length=1, max_length=20)
