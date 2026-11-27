from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime

from app.domain.treatments.entities import Dose, IdempotencyRecord, NotificationPreferences, Treatment
from app.domain.notifications.policy import LocalReceipt


class RepositoryConflictError(RuntimeError):
    pass


class TreatmentsRepository(ABC):
    @abstractmethod
    async def add(self, treatment: Treatment) -> Treatment: ...

    @abstractmethod
    async def list(self, user_id: str) -> list[Treatment]: ...

    @abstractmethod
    async def get(self, user_id: str, treatment_id: str) -> Treatment | None: ...

    @abstractmethod
    async def lock(self, user_id: str, treatment_id: str) -> Treatment | None: ...

    @abstractmethod
    async def update(self, treatment: Treatment) -> Treatment: ...

    @abstractmethod
    async def delete(self, user_id: str, treatment_id: str) -> bool: ...


class DosesRepository(ABC):
    @abstractmethod
    async def add_many(self, doses: list[Dose]) -> list[Dose]: ...

    @abstractmethod
    async def get(self, user_id: str, dose_id: str) -> Dose | None: ...

    @abstractmethod
    async def update(self, dose: Dose) -> Dose: ...

    @abstractmethod
    async def list_between(self, user_id: str, start: datetime, end: datetime) -> list[Dose]: ...

    @abstractmethod
    async def list_upcoming(self, user_id: str, now: datetime, limit: int) -> list[Dose]: ...

    @abstractmethod
    async def list_for_treatment(self, user_id: str, treatment_id: str) -> list[Dose]: ...

    @abstractmethod
    async def list_due(self, user_id: str, now: datetime) -> list[Dose]: ...

    @abstractmethod
    async def delete_future_pending(
        self,
        user_id: str,
        treatment_id: str,
        from_datetime: datetime,
        keep_times: set[datetime] | None = None,
    ) -> None: ...

    @abstractmethod
    async def existing_scheduled_times(self, user_id: str, treatment_id: str) -> set[datetime]: ...


class NotificationPreferencesRepository(ABC):
    @abstractmethod
    async def get(self, user_id: str, timezone: str) -> NotificationPreferences: ...

    @abstractmethod
    async def save(self, user_id: str, preferences: NotificationPreferences) -> NotificationPreferences: ...


class IdempotencyRepository(ABC):
    @abstractmethod
    async def get(self, user_id: str, key: str) -> IdempotencyRecord | None: ...

    @abstractmethod
    async def add(self, record: IdempotencyRecord) -> None: ...


class TreatmentUnitOfWork(ABC):
    treatments: TreatmentsRepository
    doses: DosesRepository
    notification_preferences: NotificationPreferencesRepository
    idempotency: IdempotencyRepository
    local_receipts: "LocalReceiptsRepository"

    @abstractmethod
    async def __aenter__(self) -> "TreatmentUnitOfWork": ...

    @abstractmethod
    async def __aexit__(self, exc_type, exc, traceback) -> None: ...

    @abstractmethod
    async def commit(self) -> None: ...

    @abstractmethod
    async def rollback(self) -> None: ...


class LocalReceiptsRepository(ABC):
    @abstractmethod
    async def list_for_device(self, user_id: str, device_id: str, dose_ids: list[str]) -> dict[str, LocalReceipt]: ...

    @abstractmethod
    async def save(self, receipt: LocalReceipt) -> None: ...
