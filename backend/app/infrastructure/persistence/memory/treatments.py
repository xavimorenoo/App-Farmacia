from __future__ import annotations

import asyncio
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.application.treatments.ports import (
    DosesRepository,
    IdempotencyRepository,
    LocalReceiptsRepository,
    NotificationPreferencesRepository,
    RepositoryConflictError,
    TreatmentsRepository,
    TreatmentUnitOfWork,
)
from app.domain.notifications.policy import LocalReceipt, is_due
from app.domain.treatments.entities import (
    Dose,
    DoseStatus,
    IdempotencyRecord,
    NotificationPreferences,
    Treatment,
    TreatmentStatus,
)


@dataclass(slots=True)
class MemoryTreatmentStore:
    treatments: dict[str, Treatment] = field(default_factory=dict)
    doses: dict[str, Dose] = field(default_factory=dict)
    notification_preferences: dict[str, NotificationPreferences] = field(default_factory=dict)
    idempotency_records: dict[tuple[str, str], IdempotencyRecord] = field(default_factory=dict)
    local_receipts: dict[tuple[str, str, str], LocalReceipt] = field(default_factory=dict)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def delete_user(self, user_id: str) -> None:
        self.treatments = {key: value for key, value in self.treatments.items() if value.user_id != user_id}
        self.doses = {key: value for key, value in self.doses.items() if value.user_id != user_id}
        self.notification_preferences.pop(user_id, None)
        self.idempotency_records = {key: value for key, value in self.idempotency_records.items() if key[0] != user_id}
        self.local_receipts = {key: value for key, value in self.local_receipts.items() if key[0] != user_id}

    def clear(self) -> None:
        self.treatments.clear()
        self.doses.clear()
        self.notification_preferences.clear()
        self.idempotency_records.clear()
        self.local_receipts.clear()
        self.lock = asyncio.Lock()


class MemoryTreatmentsRepository(TreatmentsRepository):
    def __init__(self, store: MemoryTreatmentStore) -> None:
        self._store = store

    async def add(self, treatment: Treatment) -> Treatment:
        self._store.treatments[treatment.id] = treatment
        return treatment

    async def list(self, user_id: str) -> list[Treatment]:
        return sorted(
            (item for item in self._store.treatments.values() if item.user_id == user_id),
            key=lambda item: item.created_at or datetime.min.replace(tzinfo=UTC),
            reverse=True,
        )

    async def get(self, user_id: str, treatment_id: str) -> Treatment | None:
        value = self._store.treatments.get(treatment_id)
        return value if value and value.user_id == user_id else None

    async def update(self, treatment: Treatment) -> Treatment:
        current = self._store.treatments.get(treatment.id)
        if current is None or current.user_id != treatment.user_id:
            raise ValueError("Tratamiento fuera del ambito del usuario.")
        if treatment.version != current.version + 1:
            raise RepositoryConflictError("El tratamiento ha cambiado en otro dispositivo.")
        self._store.treatments[treatment.id] = treatment
        return treatment

    async def lock(self, user_id: str, treatment_id: str) -> Treatment | None:
        return await self.get(user_id, treatment_id)

    async def delete(self, user_id: str, treatment_id: str) -> bool:
        current = await self.get(user_id, treatment_id)
        if current is None:
            return False
        del self._store.treatments[treatment_id]
        self._store.doses = {
            key: value for key, value in self._store.doses.items() if value.treatment_id != treatment_id
        }
        self._store.local_receipts = {
            key: value for key, value in self._store.local_receipts.items() if value.dose_id in self._store.doses
        }
        return True


class MemoryDosesRepository(DosesRepository):
    def __init__(self, store: MemoryTreatmentStore) -> None:
        self._store = store

    async def add_many(self, doses: list[Dose]) -> list[Dose]:
        for dose in doses:
            self._store.doses[dose.id] = dose
        return doses

    async def get(self, user_id: str, dose_id: str) -> Dose | None:
        value = self._store.doses.get(dose_id)
        return value if value and value.user_id == user_id else None

    async def update(self, dose: Dose) -> Dose:
        current = self._store.doses.get(dose.id)
        if current is None or current.user_id != dose.user_id:
            raise ValueError("Dosis fuera del ambito del usuario.")
        if dose.version != current.version + 1:
            raise RepositoryConflictError("La dosis ha cambiado en otro dispositivo.")
        self._store.doses[dose.id] = dose
        return dose

    async def list_between(self, user_id: str, start: datetime, end: datetime) -> list[Dose]:
        return self._sorted(
            value
            for value in self._store.doses.values()
            if value.user_id == user_id and start <= value.scheduled_at < end
        )

    async def list_upcoming(self, user_id: str, now: datetime, limit: int) -> list[Dose]:
        values = self._sorted(
            value
            for value in self._store.doses.values()
            if value.user_id == user_id
            and value.status == DoseStatus.pending
            and value.scheduled_at >= now
            and self._store.treatments[value.treatment_id].status == TreatmentStatus.active
        )
        return values[:limit]

    async def list_for_treatment(self, user_id: str, treatment_id: str) -> list[Dose]:
        return self._sorted(
            value
            for value in self._store.doses.values()
            if value.user_id == user_id and value.treatment_id == treatment_id
        )

    async def list_due(self, user_id: str, now: datetime) -> list[Dose]:
        return self._sorted(
            value
            for value in self._store.doses.values()
            if value.user_id == user_id
            and value.status == DoseStatus.pending
            and value.notification_scheduled
            and self._store.treatments[value.treatment_id].reminder_enabled
            and is_due(value.scheduled_at, self._store.treatments[value.treatment_id].reminder_minutes_before, now)
            and self._store.treatments[value.treatment_id].status == TreatmentStatus.active
        )

    async def delete_future_pending(
        self,
        user_id: str,
        treatment_id: str,
        from_datetime: datetime,
        keep_times: set[datetime] | None = None,
    ) -> None:
        self._store.doses = {
            key: value
            for key, value in self._store.doses.items()
            if not (
                value.user_id == user_id
                and value.treatment_id == treatment_id
                and value.status == DoseStatus.pending
                and value.scheduled_at >= from_datetime
                and value.scheduled_at not in (keep_times or set())
            )
        }
        self._store.local_receipts = {
            key: value for key, value in self._store.local_receipts.items() if value.dose_id in self._store.doses
        }

    async def existing_scheduled_times(self, user_id: str, treatment_id: str) -> set[datetime]:
        return {
            value.scheduled_at
            for value in self._store.doses.values()
            if value.user_id == user_id and value.treatment_id == treatment_id
        }

    @staticmethod
    def _sorted(values) -> list[Dose]:
        return sorted(values, key=lambda value: value.scheduled_at)


class MemoryNotificationPreferencesRepository(NotificationPreferencesRepository):
    def __init__(self, store: MemoryTreatmentStore) -> None:
        self._store = store

    async def get(self, user_id: str, timezone: str) -> NotificationPreferences:
        return self._store.notification_preferences.get(
            user_id,
            NotificationPreferences(timezone=timezone, updated_at=datetime.now(UTC)),
        )

    async def save(self, user_id: str, preferences: NotificationPreferences) -> NotificationPreferences:
        self._store.notification_preferences[user_id] = preferences
        return preferences


class MemoryIdempotencyRepository(IdempotencyRepository):
    def __init__(self, store: MemoryTreatmentStore) -> None:
        self._store = store

    async def get(self, user_id: str, key: str) -> IdempotencyRecord | None:
        return self._store.idempotency_records.get((user_id, key))

    async def add(self, record: IdempotencyRecord) -> None:
        if (record.user_id, record.key) in self._store.idempotency_records:
            raise RepositoryConflictError("La clave de idempotencia ya se uso. Actualiza antes de continuar.")
        self._store.idempotency_records[(record.user_id, record.key)] = record


class InMemoryTreatmentUnitOfWork(TreatmentUnitOfWork):
    def __init__(self, store: MemoryTreatmentStore) -> None:
        self.store = store
        self.treatments = MemoryTreatmentsRepository(store)
        self.doses = MemoryDosesRepository(store)
        self.notification_preferences = MemoryNotificationPreferencesRepository(store)
        self.idempotency = MemoryIdempotencyRepository(store)
        self.local_receipts = MemoryLocalReceiptsRepository(store)
        self._snapshot: MemoryTreatmentStore | None = None
        self._committed = False

    async def __aenter__(self) -> "InMemoryTreatmentUnitOfWork":
        await self.store.lock.acquire()
        self._snapshot = MemoryTreatmentStore(
            treatments=deepcopy(self.store.treatments),
            doses=deepcopy(self.store.doses),
            notification_preferences=deepcopy(self.store.notification_preferences),
            idempotency_records=deepcopy(self.store.idempotency_records),
            local_receipts=deepcopy(self.store.local_receipts),
        )
        self._committed = False
        return self

    async def __aexit__(self, exc_type, exc, traceback) -> None:
        try:
            if exc_type is not None or not self._committed:
                await self.rollback()
        finally:
            self.store.lock.release()

    async def commit(self) -> None:
        self._committed = True

    async def rollback(self) -> None:
        if self._snapshot is None:
            return
        self.store.treatments = self._snapshot.treatments
        self.store.doses = self._snapshot.doses
        self.store.notification_preferences = self._snapshot.notification_preferences
        self.store.idempotency_records = self._snapshot.idempotency_records
        self.store.local_receipts = self._snapshot.local_receipts


class MemoryLocalReceiptsRepository(LocalReceiptsRepository):
    def __init__(self, store: MemoryTreatmentStore):
        self._store = store

    async def list_for_device(self, user_id: str, device_id: str, dose_ids: list[str]) -> dict[str, LocalReceipt]:
        return {
            value.dose_id: value
            for value in self._store.local_receipts.values()
            if value.user_id == user_id and value.device_id == device_id and value.dose_id in dose_ids
        }

    async def save(self, receipt: LocalReceipt) -> None:
        self._store.local_receipts[(receipt.user_id, receipt.dose_id, receipt.device_id)] = receipt


memory_treatment_store = MemoryTreatmentStore()
