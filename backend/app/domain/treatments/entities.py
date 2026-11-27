from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from typing import Any


class TreatmentStatus(StrEnum):
    active = "active"
    paused = "paused"
    completed = "completed"
    cancelled = "cancelled"


class TreatmentSource(StrEnum):
    manual = "manual"
    ocr = "ocr"
    cima = "cima"


class FrequencyType(StrEnum):
    every_hours = "every_hours"
    times_per_day = "times_per_day"
    specific_times = "specific_times"


class DoseStatus(StrEnum):
    pending = "pending"
    taken = "taken"
    skipped = "skipped"
    missed = "missed"


@dataclass(frozen=True, slots=True)
class Treatment:
    id: str
    user_id: str
    medicine_name: str
    nregistro: str | None
    dosage_text: str
    instructions: str | None
    start_date: date
    end_date: date
    frequency_type: FrequencyType
    frequency_value: int | None
    times_per_day: int | None
    specific_times: list[str] = field(default_factory=list)
    status: TreatmentStatus = TreatmentStatus.active
    source: TreatmentSource = TreatmentSource.manual
    reminder_enabled: bool = False
    reminder_minutes_before: int = 10
    timezone: str = "Europe/Madrid"
    version: int = 1
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Dose:
    id: str
    user_id: str
    treatment_id: str
    medicine_name: str
    dosage_text: str
    instructions: str | None
    scheduled_at: datetime
    status: DoseStatus = DoseStatus.pending
    taken_at: datetime | None = None
    notes: str | None = None
    notification_scheduled: bool = False
    notification_sent: bool = False
    notification_sent_at: datetime | None = None
    version: int = 1
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class NotificationPreferences:
    enabled: bool = False
    reminder_minutes_before: int = 10
    polling_interval_seconds: int = 60
    timezone: str = "Europe/Madrid"
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class IdempotencyRecord:
    user_id: str
    key: str
    action: str | None
    resource_id: str
    request_hash: str | None
    response_payload: dict[str, Any] | None
    created_at: datetime
