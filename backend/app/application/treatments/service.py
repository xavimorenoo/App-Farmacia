from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Literal
from uuid import uuid4

from app.application.treatments.ports import RepositoryConflictError, TreatmentUnitOfWork
from app.domain.notifications.policy import DELIVERY_LEASE, LEGACY_DEVICE, LocalReceipt, is_due
from app.domain.treatments.entities import (
    Dose,
    DoseStatus,
    FrequencyType,
    IdempotencyRecord,
    NotificationPreferences,
    Treatment,
    TreatmentSource,
    TreatmentStatus,
)
from app.domain.treatments.rules import (
    TreatmentRuleViolation,
    as_public_dose,
    generate_doses,
    timezone_for,
    validate_treatment,
)


class TreatmentValidationError(ValueError):
    pass


class TreatmentConflictError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class TreatmentInput:
    medicine_name: str
    nregistro: str | None
    dosage_text: str
    instructions: str | None
    start_date: date
    end_date: date
    frequency_type: FrequencyType
    frequency_value: int | None
    times_per_day: int | None
    specific_times: list[str]
    status: TreatmentStatus
    source: TreatmentSource
    reminder_enabled: bool
    reminder_minutes_before: int
    timezone: str


@dataclass(frozen=True, slots=True)
class TreatmentWithDoses:
    treatment: Treatment
    doses: list[Dose]


@dataclass(frozen=True, slots=True)
class TodaySnapshot:
    target_date: date
    timezone: str
    next_dose: Dose | None
    doses: list[Dose]
    active_treatments: list[Treatment]
    treatment_summary: dict[str, int]
    synced_at: datetime


class TreatmentApplicationService:
    def __init__(
        self,
        unit_of_work_factory: Callable[[], TreatmentUnitOfWork],
        *,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
    ) -> None:
        self._unit_of_work_factory = unit_of_work_factory
        self._clock = clock or (lambda: datetime.now(UTC))
        self._id_factory = id_factory or (lambda: str(uuid4()))

    async def create_treatment(self, payload: TreatmentInput, user_id: str) -> TreatmentWithDoses:
        now = self._clock()
        treatment = Treatment(
            id=self._id_factory(),
            user_id=user_id,
            **asdict(payload),
            version=1,
            created_at=now,
            updated_at=now,
        )
        self._validate(treatment)
        doses = self._generate(treatment, now, None)
        async with self._unit_of_work_factory() as unit:
            await unit.treatments.add(treatment)
            await unit.doses.add_many(doses)
            await unit.commit()
        return TreatmentWithDoses(treatment, [self._public(dose) for dose in doses])

    async def list_treatments(self, user_id: str) -> list[Treatment]:
        async with self._unit_of_work_factory() as unit:
            return await unit.treatments.list(user_id)

    async def get_treatment(self, treatment_id: str, user_id: str) -> Treatment | None:
        async with self._unit_of_work_factory() as unit:
            return await unit.treatments.get(user_id, treatment_id)

    async def update_treatment(
        self,
        treatment_id: str,
        changes: dict[str, Any],
        user_id: str,
        expected_version: int | None,
    ) -> TreatmentWithDoses | None:
        async with self._unit_of_work_factory() as unit:
            current = await unit.treatments.lock(user_id, treatment_id)
            if current is None:
                return None
            now = self._clock()
            if expected_version is not None and expected_version != current.version:
                raise TreatmentConflictError(
                    "El tratamiento ha cambiado en otro dispositivo. Actualiza antes de continuar."
                )
            merged = self._merge_treatment(current, changes, now)
            self._validate(merged)
            previous_doses = await unit.doses.list_for_treatment(user_id, treatment_id)
            schedule_fields = (
                "start_date",
                "end_date",
                "frequency_type",
                "frequency_value",
                "times_per_day",
                "specific_times",
                "timezone",
                "status",
            )
            schedule_changed = any(getattr(current, field) != getattr(merged, field) for field in schedule_fields)
            if schedule_changed:
                candidate_doses = self._generate(merged, now, now)
            elif merged.status == TreatmentStatus.active:
                candidate_doses = [
                    dose for dose in previous_doses if dose.status == DoseStatus.pending and dose.scheduled_at >= now
                ]
            else:
                candidate_doses = []
            try:
                await unit.treatments.update(merged)
                # Match by UTC instant, retaining IDs and all confirmed history.
                desired = {dose.scheduled_at for dose in candidate_doses}
                await unit.doses.delete_future_pending(user_id, merged.id, now, desired)
                existing = {dose.scheduled_at: dose for dose in previous_doses}
                new_doses = []
                for candidate in candidate_doses:
                    dose = existing.get(candidate.scheduled_at)
                    if dose is None:
                        new_doses.append(candidate)
                    elif dose.status == DoseStatus.pending and dose.scheduled_at >= now:
                        details = {
                            "medicine_name": merged.medicine_name,
                            "dosage_text": merged.dosage_text,
                            "instructions": merged.instructions,
                            "notification_scheduled": merged.reminder_enabled,
                        }
                        if any(getattr(dose, field) != value for field, value in details.items()):
                            await unit.doses.update(
                                replace(
                                    dose,
                                    **details,
                                    version=dose.version + 1,
                                    updated_at=now,
                                )
                            )
                await unit.doses.add_many(new_doses)
                doses = await unit.doses.list_for_treatment(user_id, merged.id)
                await unit.commit()
            except RepositoryConflictError as exc:
                raise TreatmentConflictError(str(exc)) from exc
        return TreatmentWithDoses(merged, [self._public(dose) for dose in doses])

    async def delete_treatment(
        self,
        treatment_id: str,
        user_id: str,
        expected_version: int | None = None,
    ) -> bool:
        async with self._unit_of_work_factory() as unit:
            current = await unit.treatments.lock(user_id, treatment_id)
            if current is None:
                return False
            if expected_version is not None and current.version != expected_version:
                raise TreatmentConflictError(
                    "El tratamiento ha cambiado en otro dispositivo. Actualiza antes de eliminarlo."
                )
            deleted = await unit.treatments.delete(user_id, treatment_id)
            await unit.commit()
            return deleted

    async def list_doses_by_date(self, target_date: date, user_id: str, user_timezone: str) -> list[Dose]:
        start, end = self._utc_date_bounds(target_date, user_timezone)
        async with self._unit_of_work_factory() as unit:
            doses = await unit.doses.list_between(user_id, start, end)
        return [self._public(dose) for dose in doses]

    async def list_upcoming_doses(self, user_id: str, limit: int = 12) -> list[Dose]:
        async with self._unit_of_work_factory() as unit:
            doses = await unit.doses.list_upcoming(user_id, self._clock(), limit)
        return [self._public(dose) for dose in doses]

    async def list_doses_for_treatment(self, treatment_id: str, user_id: str) -> list[Dose]:
        async with self._unit_of_work_factory() as unit:
            doses = await unit.doses.list_for_treatment(user_id, treatment_id)
        return [self._public(dose) for dose in doses]

    async def mark_dose(
        self,
        dose_id: str,
        action: Literal["taken", "skipped", "pending"],
        user_id: str,
        *,
        notes: str | None,
        expected_version: int | None,
        idempotency_key: str | None,
        occurred_at: datetime | None = None,
    ) -> Dose | None:
        if occurred_at is not None:
            if occurred_at.tzinfo is None or occurred_at.utcoffset() is None:
                raise TreatmentConflictError("La hora registrada debe incluir zona horaria.")
            occurred_at = occurred_at.astimezone(UTC)
        request_hash = self._request_hash(action, dose_id, notes, expected_version, occurred_at)
        async with self._unit_of_work_factory() as unit:
            if idempotency_key:
                existing = await unit.idempotency.get(user_id, idempotency_key)
                if existing is not None:
                    return await self._replay_idempotent(unit, existing, action, dose_id, request_hash, user_id)
            dose = await unit.doses.get(user_id, dose_id)
            if dose is None:
                return None
            # Serialize schedule edits and dose actions using the same parent lock.
            if await unit.treatments.lock(user_id, dose.treatment_id) is None:
                return None
            if idempotency_key:
                existing = await unit.idempotency.get(user_id, idempotency_key)
                if existing is not None:
                    return await self._replay_idempotent(unit, existing, action, dose_id, request_hash, user_id)
            dose = await unit.doses.get(user_id, dose_id)
            if dose is None:
                return None
            if expected_version is not None and expected_version != dose.version:
                raise TreatmentConflictError("La dosis ha cambiado en otro dispositivo. Actualiza antes de continuar.")
            now = self._clock()
            if occurred_at is not None and occurred_at > now + timedelta(minutes=5):
                raise TreatmentConflictError("La hora registrada esta en el futuro. Revisa el reloj del dispositivo.")
            updates: dict[str, Any] = {
                "notes": notes,
                "version": dose.version + 1,
                "updated_at": now,
            }
            if action == "taken":
                updates.update(status=DoseStatus.taken, taken_at=occurred_at or now)
            elif action == "skipped":
                updates.update(status=DoseStatus.skipped, taken_at=None)
            else:
                updates.update(
                    status=DoseStatus.pending,
                    taken_at=None,
                    notification_sent=False,
                    notification_sent_at=None,
                )
            saved = replace(dose, **updates)
            try:
                saved = await unit.doses.update(saved)
                public = self._public(saved)
                if idempotency_key:
                    await unit.idempotency.add(
                        IdempotencyRecord(
                            user_id=user_id,
                            key=idempotency_key,
                            action=action,
                            resource_id=dose_id,
                            request_hash=request_hash,
                            response_payload=self._dose_snapshot(public),
                            created_at=now,
                        )
                    )
                await unit.commit()
            except RepositoryConflictError as exc:
                raise TreatmentConflictError(str(exc)) from exc
            return public

    async def get_notification_preferences(self, user_id: str, timezone: str) -> NotificationPreferences:
        async with self._unit_of_work_factory() as unit:
            return await unit.notification_preferences.get(user_id, timezone)

    async def update_notification_preferences(
        self, changes: dict[str, Any], user_id: str, timezone: str
    ) -> NotificationPreferences:
        if any(value is None for value in changes.values()):
            raise TreatmentValidationError("Las preferencias de notificacion no pueden ser nulas.")
        if "timezone" in changes:
            try:
                timezone_for(changes["timezone"])
            except TreatmentRuleViolation as exc:
                raise TreatmentValidationError(str(exc)) from exc
        async with self._unit_of_work_factory() as unit:
            current = await unit.notification_preferences.get(user_id, timezone)
            preferences = replace(current, **changes, updated_at=self._clock())
            saved = await unit.notification_preferences.save(user_id, preferences)
            await unit.commit()
            return saved

    async def list_due_notifications(self, user_id: str, timezone: str, device_id: str = LEGACY_DEVICE) -> list[Dose]:
        now = self._clock()
        async with self._unit_of_work_factory() as unit:
            preferences = await unit.notification_preferences.get(user_id, timezone)
            if not preferences.enabled:
                return []
            doses = await unit.doses.list_due(user_id, now)
            receipts = await unit.local_receipts.list_for_device(user_id, device_id, [dose.id for dose in doses])
            doses = [dose for dose in doses if dose.id not in receipts or not receipts[dose.id].blocks(now)][:100]
        return [self._public(dose) for dose in doses]

    async def claim_local_notification(self, dose_id: str, user_id: str, timezone: str, device_id: str) -> str | None:
        async with self._unit_of_work_factory() as unit:
            dose = await unit.doses.get(user_id, dose_id)
            if dose is None:
                return None
            treatment = await unit.treatments.lock(user_id, dose.treatment_id)
            dose = await unit.doses.get(user_id, dose_id)
            preferences = await unit.notification_preferences.get(user_id, timezone)
            now = self._clock()
            if not treatment or not dose:
                return None
            if (
                not preferences.enabled
                or treatment.status != TreatmentStatus.active
                or not treatment.reminder_enabled
                or dose.status != DoseStatus.pending
                or not dose.notification_scheduled
                or not is_due(dose.scheduled_at, treatment.reminder_minutes_before, now)
            ):
                raise TreatmentConflictError("Este aviso ya no esta disponible.")
            receipts = await unit.local_receipts.list_for_device(user_id, device_id, [dose_id])
            if dose_id in receipts and receipts[dose_id].blocks(now):
                raise TreatmentConflictError("Este aviso ya fue reservado o mostrado en este dispositivo.")
            token = self._id_factory()
            await unit.local_receipts.save(LocalReceipt(user_id, dose_id, device_id, token, now + DELIVERY_LEASE))
            await unit.commit()
            return token

    async def mark_notification_sent(
        self,
        dose_id: str,
        user_id: str,
        device_id: str = LEGACY_DEVICE,
        claim_token: str | None = None,
    ) -> Dose | None:
        async with self._unit_of_work_factory() as unit:
            dose = await unit.doses.get(user_id, dose_id)
            if dose is None or await unit.treatments.lock(user_id, dose.treatment_id) is None:
                return None
            dose = await unit.doses.get(user_id, dose_id)
            if dose is None:
                return None
            receipts = await unit.local_receipts.list_for_device(user_id, device_id, [dose_id])
            receipt = receipts.get(dose_id)
            if (claim_token is not None and (receipt is None or receipt.claim_token != claim_token)) or (
                device_id != LEGACY_DEVICE and claim_token is None
            ):
                raise TreatmentConflictError("La reserva del aviso ha cambiado. No se confirma otro dispositivo.")
            now = self._clock()
            if receipt is None:
                receipt = LocalReceipt(user_id, dose_id, device_id, self._id_factory(), now)
            receipt = replace(receipt, sent_at=receipt.sent_at or now)
            await unit.local_receipts.save(receipt)
            await unit.commit()
            # Legacy response shape acknowledges this browser only; it never mutates the medical dose.
            return replace(self._public(dose), notification_sent=True, notification_sent_at=receipt.sent_at)

    async def get_today(self, target_date: date, user_id: str, user_timezone: str) -> TodaySnapshot:
        now = self._clock()
        start, end = self._utc_date_bounds(target_date, user_timezone)
        async with self._unit_of_work_factory() as unit:
            treatments = await unit.treatments.list(user_id)
            doses = await unit.doses.list_between(user_id, start, end)
            upcoming = await unit.doses.list_upcoming(user_id, now, 1)
        summary = {"active": 0, "paused": 0, "completed": 0, "cancelled": 0}
        for treatment in treatments:
            summary[treatment.status.value] += 1
        return TodaySnapshot(
            target_date=target_date,
            timezone=user_timezone,
            next_dose=self._public(upcoming[0]) if upcoming else None,
            doses=[self._public(dose) for dose in doses],
            active_treatments=[item for item in treatments if item.status == TreatmentStatus.active],
            treatment_summary=summary,
            synced_at=now,
        )

    def _validate(self, treatment: Treatment) -> None:
        try:
            validate_treatment(treatment)
        except (TreatmentRuleViolation, TypeError) as exc:
            raise TreatmentValidationError(str(exc)) from exc

    def _generate(self, treatment: Treatment, now: datetime, start: datetime | None) -> list[Dose]:
        try:
            return generate_doses(treatment, now=now, new_id=self._id_factory, from_datetime=start)
        except TreatmentRuleViolation as exc:
            raise TreatmentValidationError(str(exc)) from exc

    @staticmethod
    def _merge_treatment(current: Treatment, changes: dict[str, Any], now: datetime) -> Treatment:
        required = {
            "medicine_name",
            "dosage_text",
            "start_date",
            "end_date",
            "frequency_type",
            "specific_times",
            "status",
            "source",
            "reminder_enabled",
            "reminder_minutes_before",
            "timezone",
        }
        invalid_nulls = required.intersection(key for key, value in changes.items() if value is None)
        if invalid_nulls:
            raise TreatmentValidationError(f"{sorted(invalid_nulls)[0]} no puede ser nulo.")
        return replace(
            current,
            **changes,
            version=current.version + 1,
            updated_at=now,
        )

    def _public(self, dose: Dose) -> Dose:
        return as_public_dose(dose, self._clock())

    @staticmethod
    def _utc_date_bounds(target_date: date, timezone_name: str) -> tuple[datetime, datetime]:
        try:
            timezone = timezone_for(timezone_name)
        except TreatmentRuleViolation as exc:
            raise TreatmentValidationError(str(exc)) from exc
        start = datetime.combine(target_date, time.min, tzinfo=timezone).astimezone(UTC)
        end = datetime.combine(target_date + timedelta(days=1), time.min, tzinfo=timezone).astimezone(UTC)
        return start, end

    @staticmethod
    def _request_hash(
        action: str,
        dose_id: str,
        notes: str | None,
        expected_version: int | None,
        occurred_at: datetime | None = None,
    ) -> str:
        payload = {
            "action": action,
            "dose_id": dose_id,
            "notes": notes,
            "expected_version": expected_version,
        }
        # Keep hashes of legacy clients unchanged when the optional timestamp is absent.
        if occurred_at is not None:
            payload["occurred_at"] = occurred_at.isoformat()
        value = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    async def _replay_idempotent(
        self,
        unit: TreatmentUnitOfWork,
        record: IdempotencyRecord,
        action: str,
        dose_id: str,
        request_hash: str,
        user_id: str,
    ) -> Dose | None:
        if record.resource_id != dose_id:
            raise TreatmentConflictError("La clave de idempotencia ya se uso para otro recurso.")
        if record.action is not None and record.action != action:
            raise TreatmentConflictError("La clave de idempotencia ya se uso para otra accion.")
        if record.request_hash is not None and record.request_hash != request_hash:
            raise TreatmentConflictError("La clave de idempotencia ya se uso con otros datos.")
        if record.response_payload:
            return self._dose_from_snapshot(record.response_payload)
        dose = await unit.doses.get(user_id, dose_id)
        return self._public(dose) if dose else None

    @staticmethod
    def _dose_snapshot(dose: Dose) -> dict[str, Any]:
        return {
            "id": dose.id,
            "user_id": dose.user_id,
            "treatment_id": dose.treatment_id,
            "medicine_name": dose.medicine_name,
            "dosage_text": dose.dosage_text,
            "instructions": dose.instructions,
            "scheduled_at": dose.scheduled_at.isoformat(),
            "status": dose.status.value,
            "taken_at": dose.taken_at.isoformat() if dose.taken_at else None,
            "notes": dose.notes,
            "notification_scheduled": dose.notification_scheduled,
            "notification_sent": dose.notification_sent,
            "notification_sent_at": (dose.notification_sent_at.isoformat() if dose.notification_sent_at else None),
            "version": dose.version,
            "created_at": dose.created_at.isoformat() if dose.created_at else None,
            "updated_at": dose.updated_at.isoformat() if dose.updated_at else None,
        }

    @staticmethod
    def _dose_from_snapshot(value: dict[str, Any]) -> Dose:
        return Dose(
            id=value["id"],
            user_id=value["user_id"],
            treatment_id=value["treatment_id"],
            medicine_name=value["medicine_name"],
            dosage_text=value["dosage_text"],
            instructions=value.get("instructions"),
            scheduled_at=datetime.fromisoformat(value["scheduled_at"]),
            status=DoseStatus(value["status"]),
            taken_at=datetime.fromisoformat(value["taken_at"]) if value.get("taken_at") else None,
            notes=value.get("notes"),
            notification_scheduled=value["notification_scheduled"],
            notification_sent=value["notification_sent"],
            notification_sent_at=(
                datetime.fromisoformat(value["notification_sent_at"]) if value.get("notification_sent_at") else None
            ),
            version=value["version"],
            created_at=(datetime.fromisoformat(value["created_at"]) if value.get("created_at") else None),
            updated_at=(datetime.fromisoformat(value["updated_at"]) if value.get("updated_at") else None),
        )
