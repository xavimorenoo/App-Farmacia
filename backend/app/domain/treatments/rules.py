from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.domain.treatments.entities import Dose, DoseStatus, FrequencyType, Treatment, TreatmentStatus


class TreatmentRuleViolation(ValueError):
    pass


MAX_SCHEDULED_DOSES = 10_000


def timezone_for(value: str) -> ZoneInfo:
    try:
        return ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
        raise TreatmentRuleViolation("Zona horaria no valida.") from exc


def validate_treatment(value: Treatment) -> None:
    if not value.medicine_name or not value.medicine_name.strip():
        raise TreatmentRuleViolation("El nombre del medicamento es obligatorio.")
    if not value.dosage_text or not value.dosage_text.strip():
        raise TreatmentRuleViolation("La dosis es obligatoria.")
    if value.start_date > value.end_date:
        raise TreatmentRuleViolation("La fecha de inicio no puede ser posterior a la fecha de fin.")
    timezone_for(value.timezone)
    _validate_times(value.specific_times)
    if value.frequency_type == FrequencyType.every_hours and (
        not isinstance(value.frequency_value, int) or value.frequency_value < 1
    ):
        raise TreatmentRuleViolation("frequency_value es obligatorio para cada X horas.")
    if value.frequency_type == FrequencyType.times_per_day and (
        not isinstance(value.times_per_day, int) or not 1 <= value.times_per_day <= 12
    ):
        raise TreatmentRuleViolation("times_per_day es obligatorio para X veces al dia.")
    if (
        value.frequency_type == FrequencyType.times_per_day
        and value.specific_times
        and len(value.specific_times) != value.times_per_day
    ):
        raise TreatmentRuleViolation("El numero de horas debe coincidir con las tomas indicadas al dia.")
    if value.frequency_type == FrequencyType.specific_times and not value.specific_times:
        raise TreatmentRuleViolation("specific_times es obligatorio para horas concretas.")
    if len(value.specific_times) != len(set(value.specific_times)):
        raise TreatmentRuleViolation("Las horas de toma no pueden estar duplicadas.")


def generate_doses(
    treatment: Treatment,
    *,
    now: datetime,
    new_id: Callable[[], str],
    from_datetime: datetime | None,
) -> list[Dose]:
    if treatment.status != TreatmentStatus.active:
        return []
    scheduled_times = scheduled_datetimes(treatment, from_datetime=from_datetime)
    if from_datetime is not None:
        scheduled_times = [item for item in scheduled_times if item >= from_datetime]
    return [
        Dose(
            id=new_id(),
            user_id=treatment.user_id,
            treatment_id=treatment.id,
            medicine_name=treatment.medicine_name,
            dosage_text=treatment.dosage_text,
            instructions=treatment.instructions,
            scheduled_at=scheduled_at,
            notification_scheduled=treatment.reminder_enabled,
            created_at=now,
            updated_at=now,
        )
        for scheduled_at in scheduled_times
    ]


def scheduled_datetimes(treatment: Treatment, *, from_datetime: datetime | None = None) -> list[datetime]:
    timezone = timezone_for(treatment.timezone)
    start = datetime.combine(treatment.start_date, time.min, tzinfo=timezone)
    end = datetime.combine(treatment.end_date, time.max.replace(microsecond=0), tzinfo=timezone)
    if treatment.frequency_type == FrequencyType.every_hours:
        if treatment.specific_times:
            hour, minute = (int(part) for part in treatment.specific_times[0].split(":"))
            start = datetime.combine(treatment.start_date, time(hour=hour, minute=minute), tzinfo=timezone)
        # An interval measures elapsed hours, not wall-clock hours across DST.
        start = _unambiguous_local(start.replace(tzinfo=None), timezone)
        return _every_hours(start, end.astimezone(UTC), treatment.frequency_value or 24)

    daily_times = treatment.specific_times
    if treatment.frequency_type == FrequencyType.times_per_day and not daily_times:
        daily_times = _default_times_per_day(treatment.times_per_day or 1)
    first_day = treatment.start_date
    if from_datetime is not None:
        first_day = max(first_day, from_datetime.astimezone(timezone).date())
    return [
        value.astimezone(UTC) for value in _daily_specific_times(first_day, treatment.end_date, daily_times, timezone)
    ]


def as_public_dose(dose: Dose, now: datetime) -> Dose:
    scheduled_at = dose.scheduled_at
    if scheduled_at.tzinfo is None:
        scheduled_at = scheduled_at.replace(tzinfo=UTC)
        dose = replace(dose, scheduled_at=scheduled_at)
    if dose.status == DoseStatus.pending and scheduled_at < now:
        return replace(dose, status=DoseStatus.missed)
    return dose


def _validate_times(values: list[str]) -> None:
    for item in values:
        hour, separator, minute = item.partition(":")
        if (
            separator != ":"
            or len(hour) != 2
            or len(minute) != 2
            or not hour.isascii()
            or not minute.isascii()
            or not hour.isdigit()
            or not minute.isdigit()
        ):
            raise TreatmentRuleViolation("specific_times debe contener horas HH:MM.")
        if int(hour) > 23 or int(minute) > 59:
            raise TreatmentRuleViolation("specific_times debe contener horas validas HH:MM.")


def _every_hours(start: datetime, end: datetime, hours: int) -> list[datetime]:
    try:
        interval = timedelta(hours=hours)
    except OverflowError as exc:
        raise TreatmentRuleViolation("El intervalo de horas es demasiado grande.") from exc
    count = (end - start) // interval + 1
    _validate_count(count)
    return [start + interval * index for index in range(count)]


def _validate_count(count: int) -> None:
    if count > MAX_SCHEDULED_DOSES:
        raise TreatmentRuleViolation(
            f"La planificacion supera el limite de {MAX_SCHEDULED_DOSES} tomas por tratamiento. "
            "No se ha guardado ni recortado la pauta."
        )


def _unambiguous_local(value: datetime, timezone: ZoneInfo) -> datetime:
    candidates = {
        candidate
        for fold in (0, 1)
        if (candidate := value.replace(tzinfo=timezone, fold=fold).astimezone(UTC))
        .astimezone(timezone)
        .replace(tzinfo=None)
        == value
    }
    if len(candidates) != 1:
        reason = "no existe" if not candidates else "se repite"
        raise TreatmentRuleViolation(
            f"La hora {value:%d/%m/%Y %H:%M} {reason} en {timezone.key} por un cambio horario. "
            "Revisa la pauta con tu medico o farmaceutico; no se ha desplazado ninguna toma."
        )
    return candidates.pop()


def _daily_specific_times(
    start_date: date,
    end_date: date,
    specific_times: list[str],
    timezone: ZoneInfo,
) -> list[datetime]:
    values: list[datetime] = []
    _validate_count(max(0, (end_date - start_date).days + 1) * len(specific_times))
    current = start_date
    while current <= end_date:
        for item in sorted(specific_times):
            hour, minute = (int(part) for part in item.split(":"))
            values.append(_unambiguous_local(datetime.combine(current, time(hour=hour, minute=minute)), timezone))
        if current == end_date:
            break
        current += timedelta(days=1)
    return sorted(values)


def _default_times_per_day(times_per_day: int) -> list[str]:
    defaults = {
        1: ["09:00"],
        2: ["09:00", "21:00"],
        3: ["08:00", "14:00", "22:00"],
        4: ["08:00", "12:00", "16:00", "22:00"],
    }
    if times_per_day in defaults:
        return defaults[times_per_day]
    step = (22 - 8) / (times_per_day - 1)
    return [f"{round(8 + (step * index)):02d}:00" for index in range(times_per_day)]
