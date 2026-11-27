from datetime import date, datetime

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

from app.domain.treatments.entities import (
    DoseStatus,
    FrequencyType,
    TreatmentSource,
    TreatmentStatus,
)


class NotificationPreferences(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    enabled: bool = False
    reminder_minutes_before: int = Field(default=10, ge=0, le=1440)
    polling_interval_seconds: int = Field(default=60, ge=15, le=3600)
    timezone: str = "Europe/Madrid"
    updated_at: datetime | None = None


class NotificationPreferencesPatch(BaseModel):
    enabled: bool | None = None
    reminder_minutes_before: int | None = Field(default=None, ge=0, le=1440)
    polling_interval_seconds: int | None = Field(default=None, ge=15, le=3600)
    timezone: str | None = Field(default=None, min_length=3, max_length=80)


class TreatmentBase(BaseModel):
    medicine_name: str = Field(min_length=1, max_length=300)
    nregistro: str | None = Field(default=None, max_length=40)
    dosage_text: str = Field(min_length=1, max_length=300)
    instructions: str | None = None
    start_date: date
    end_date: date
    frequency_type: FrequencyType
    frequency_value: int | None = Field(default=None, ge=1)
    times_per_day: int | None = Field(default=None, ge=1, le=12)
    specific_times: list[str] = Field(default_factory=list)
    status: TreatmentStatus = TreatmentStatus.active
    source: TreatmentSource = TreatmentSource.manual
    reminder_enabled: bool = False
    reminder_minutes_before: int = Field(default=10, ge=0, le=1440)
    timezone: str = Field(default="Europe/Madrid", min_length=3, max_length=80)

    @field_validator("specific_times")
    @classmethod
    def validate_specific_times(cls, value: list[str]) -> list[str]:
        for item in value:
            hour, separator, minute = item.partition(":")
            if separator != ":" or not hour.isdigit() or not minute.isdigit():
                raise ValueError("specific_times debe contener horas HH:MM.")
            if int(hour) > 23 or int(minute) > 59:
                raise ValueError("specific_times debe contener horas validas HH:MM.")
        return value


class TreatmentCreate(TreatmentBase):
    prescription_draft_id: str | None = Field(default=None, min_length=1, max_length=36)


class TreatmentPatch(BaseModel):
    medicine_name: str | None = Field(default=None, min_length=1, max_length=300)
    nregistro: str | None = Field(default=None, max_length=40)
    dosage_text: str | None = Field(default=None, min_length=1, max_length=300)
    instructions: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    frequency_type: FrequencyType | None = None
    frequency_value: int | None = Field(default=None, ge=1)
    times_per_day: int | None = Field(default=None, ge=1, le=12)
    specific_times: list[str] | None = None
    status: TreatmentStatus | None = None
    source: TreatmentSource | None = None
    reminder_enabled: bool | None = None
    reminder_minutes_before: int | None = Field(default=None, ge=0, le=1440)
    timezone: str | None = Field(default=None, min_length=3, max_length=80)
    expected_version: int | None = Field(default=None, ge=1)

    @field_validator("specific_times")
    @classmethod
    def validate_specific_times(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return value
        return TreatmentBase.validate_specific_times(value)


class Treatment(TreatmentBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str | None = Field(default=None, exclude=True)
    version: int = 1
    created_at: datetime
    updated_at: datetime


class Dose(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str | None = Field(default=None, exclude=True)
    treatment_id: str
    medicine_name: str
    dosage_text: str
    instructions: str | None = None
    scheduled_at: datetime
    status: DoseStatus
    taken_at: datetime | None = None
    notes: str | None = None
    notification_scheduled: bool = False
    notification_sent: bool = False
    notification_sent_at: datetime | None = None
    version: int = 1
    created_at: datetime
    updated_at: datetime


class DoseActionRequest(BaseModel):
    notes: str | None = None
    expected_version: int | None = Field(default=None, ge=1)
    occurred_at: AwareDatetime | None = None


class TreatmentWithDoses(BaseModel):
    treatment: Treatment
    doses: list[Dose]
