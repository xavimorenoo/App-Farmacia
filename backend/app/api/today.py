from datetime import date

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import current_user
from app.application.treatments.service import TreatmentApplicationService
from app.repositories.auth_repository import AuthUser
from app.repositories.registry import get_treatment_service
from app.schemas.treatment import Dose, Treatment
from app.schemas.today import TodayResponse, TreatmentSummary


router = APIRouter()


@router.get("", response_model=TodayResponse)
async def today(
    target_date: date = Query(default_factory=date.today, alias="date"),
    user: AuthUser = Depends(current_user),
    service: TreatmentApplicationService = Depends(get_treatment_service),
) -> TodayResponse:
    snapshot = await service.get_today(target_date, user.id, user.timezone)
    return TodayResponse(
        date=snapshot.target_date,
        timezone=snapshot.timezone,
        next_dose=Dose.model_validate(snapshot.next_dose) if snapshot.next_dose else None,
        doses=[Dose.model_validate(item) for item in snapshot.doses],
        active_treatments=[Treatment.model_validate(item) for item in snapshot.active_treatments],
        treatment_summary=TreatmentSummary(**snapshot.treatment_summary),
        synced_at=snapshot.synced_at,
    )
