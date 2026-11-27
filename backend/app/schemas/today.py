from datetime import date, datetime

from pydantic import BaseModel, Field

from app.schemas.treatment import Dose, Treatment


class TreatmentSummary(BaseModel):
    active: int = 0
    paused: int = 0
    completed: int = 0
    cancelled: int = 0


class TodayResponse(BaseModel):
    date: date
    timezone: str
    next_dose: Dose | None = None
    doses: list[Dose] = Field(default_factory=list)
    active_treatments: list[Treatment] = Field(default_factory=list)
    treatment_summary: TreatmentSummary
    synced_at: datetime
