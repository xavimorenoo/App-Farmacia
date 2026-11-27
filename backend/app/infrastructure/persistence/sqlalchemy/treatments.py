from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.application.treatments.ports import (
    DosesRepository,
    IdempotencyRepository,
    LocalReceiptsRepository,
    NotificationPreferencesRepository,
    RepositoryConflictError,
    TreatmentsRepository,
    TreatmentUnitOfWork,
)
from app.db.models import (
    DoseRow,
    IdempotencyKeyRow,
    LocalNotificationReceiptRow,
    NotificationPreferenceRow,
    TreatmentRow,
)
from app.domain.notifications.policy import LocalReceipt
from app.infrastructure.persistence.sqlalchemy.notification_policy import due_conditions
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


class SqlAlchemyTreatmentsRepository(TreatmentsRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, treatment: Treatment) -> Treatment:
        self._session.add(_treatment_row(treatment))
        return treatment

    async def list(self, user_id: str) -> list[Treatment]:
        rows = (
            await self._session.scalars(
                select(TreatmentRow).where(TreatmentRow.user_id == user_id).order_by(TreatmentRow.created_at.desc())
            )
        ).all()
        return [_to_treatment(row) for row in rows]

    async def get(self, user_id: str, treatment_id: str) -> Treatment | None:
        row = await self._session.scalar(
            select(TreatmentRow).where(
                TreatmentRow.id == treatment_id,
                TreatmentRow.user_id == user_id,
            )
        )
        return _to_treatment(row) if row else None

    async def update(self, treatment: Treatment) -> Treatment:
        values = _treatment_values(treatment)
        result = await self._session.execute(
            update(TreatmentRow)
            .where(
                TreatmentRow.id == treatment.id,
                TreatmentRow.user_id == treatment.user_id,
                TreatmentRow.version == treatment.version - 1,
            )
            .values(**values)
        )
        if not result.rowcount:
            raise RepositoryConflictError("El tratamiento ha cambiado en otro dispositivo.")
        return treatment

    async def lock(self, user_id: str, treatment_id: str) -> Treatment | None:
        row = await self._session.scalar(
            select(TreatmentRow)
            .where(
                TreatmentRow.id == treatment_id,
                TreatmentRow.user_id == user_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return _to_treatment(row) if row else None

    async def delete(self, user_id: str, treatment_id: str) -> bool:
        result = await self._session.execute(
            delete(TreatmentRow).where(
                TreatmentRow.id == treatment_id,
                TreatmentRow.user_id == user_id,
            )
        )
        return bool(result.rowcount)


class SqlAlchemyDosesRepository(DosesRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_many(self, doses: list[Dose]) -> list[Dose]:
        self._session.add_all(_dose_row(dose) for dose in doses)
        return doses

    async def get(self, user_id: str, dose_id: str) -> Dose | None:
        row = await self._session.scalar(
            select(DoseRow)
            .where(DoseRow.id == dose_id, DoseRow.user_id == user_id)
            .execution_options(populate_existing=True)
        )
        return _to_dose(row) if row else None

    async def update(self, dose: Dose) -> Dose:
        result = await self._session.execute(
            update(DoseRow)
            .where(
                DoseRow.id == dose.id,
                DoseRow.user_id == dose.user_id,
                DoseRow.version == dose.version - 1,
            )
            .values(**_dose_values(dose))
        )
        if not result.rowcount:
            raise RepositoryConflictError("La dosis ha cambiado en otro dispositivo.")
        return dose

    async def list_between(self, user_id: str, start: datetime, end: datetime) -> list[Dose]:
        rows = (
            await self._session.scalars(
                select(DoseRow)
                .where(
                    DoseRow.user_id == user_id,
                    DoseRow.scheduled_at >= start,
                    DoseRow.scheduled_at < end,
                )
                .order_by(DoseRow.scheduled_at)
            )
        ).all()
        return [_to_dose(row) for row in rows]

    async def list_upcoming(self, user_id: str, now: datetime, limit: int) -> list[Dose]:
        rows = (
            await self._session.scalars(
                select(DoseRow)
                .join(TreatmentRow, TreatmentRow.id == DoseRow.treatment_id)
                .where(
                    DoseRow.user_id == user_id,
                    TreatmentRow.user_id == user_id,
                    TreatmentRow.status == TreatmentStatus.active.value,
                    DoseRow.status == DoseStatus.pending.value,
                    DoseRow.scheduled_at >= now,
                )
                .order_by(DoseRow.scheduled_at)
                .limit(limit)
            )
        ).all()
        return [_to_dose(row) for row in rows]

    async def list_for_treatment(self, user_id: str, treatment_id: str) -> list[Dose]:
        rows = (
            await self._session.scalars(
                select(DoseRow)
                .where(
                    DoseRow.user_id == user_id,
                    DoseRow.treatment_id == treatment_id,
                )
                .order_by(DoseRow.scheduled_at)
            )
        ).all()
        return [_to_dose(row) for row in rows]

    async def list_due(self, user_id: str, now: datetime) -> list[Dose]:
        rows = (
            await self._session.scalars(
                select(DoseRow)
                .join(TreatmentRow, TreatmentRow.id == DoseRow.treatment_id)
                .where(
                    DoseRow.user_id == user_id,
                    TreatmentRow.user_id == user_id,
                    TreatmentRow.status == TreatmentStatus.active.value,
                    due_conditions(now),
                )
                .order_by(DoseRow.scheduled_at)
            )
        ).all()
        return [_to_dose(row) for row in rows]

    async def delete_future_pending(
        self,
        user_id: str,
        treatment_id: str,
        from_datetime: datetime,
        keep_times: set[datetime] | None = None,
    ) -> None:
        keep = keep_times or set()
        await self._session.execute(
            delete(DoseRow).where(
                DoseRow.user_id == user_id,
                DoseRow.treatment_id == treatment_id,
                DoseRow.status == DoseStatus.pending.value,
                DoseRow.scheduled_at >= from_datetime,
                DoseRow.scheduled_at.not_in(keep),
            )
        )

    async def existing_scheduled_times(self, user_id: str, treatment_id: str) -> set[datetime]:
        values = await self._session.scalars(
            select(DoseRow.scheduled_at).where(
                DoseRow.user_id == user_id,
                DoseRow.treatment_id == treatment_id,
            )
        )
        return set(values.all())


class SqlAlchemyNotificationPreferencesRepository(NotificationPreferencesRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, user_id: str, timezone: str) -> NotificationPreferences:
        row = await self._session.get(NotificationPreferenceRow, user_id)
        if row is None:
            return NotificationPreferences(timezone=timezone, updated_at=datetime.now(UTC))
        return NotificationPreferences(
            enabled=row.enabled,
            reminder_minutes_before=row.reminder_minutes_before,
            polling_interval_seconds=row.polling_interval_seconds,
            timezone=row.timezone,
            updated_at=row.updated_at,
        )

    async def save(self, user_id: str, preferences: NotificationPreferences) -> NotificationPreferences:
        row = await self._session.get(NotificationPreferenceRow, user_id)
        if row is None:
            self._session.add(
                NotificationPreferenceRow(
                    user_id=user_id,
                    enabled=preferences.enabled,
                    reminder_minutes_before=preferences.reminder_minutes_before,
                    polling_interval_seconds=preferences.polling_interval_seconds,
                    timezone=preferences.timezone,
                    updated_at=preferences.updated_at,
                )
            )
        else:
            row.enabled = preferences.enabled
            row.reminder_minutes_before = preferences.reminder_minutes_before
            row.polling_interval_seconds = preferences.polling_interval_seconds
            row.timezone = preferences.timezone
            row.updated_at = preferences.updated_at
        return preferences


class SqlAlchemyIdempotencyRepository(IdempotencyRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, user_id: str, key: str) -> IdempotencyRecord | None:
        row = await self._session.scalar(
            select(IdempotencyKeyRow).where(
                IdempotencyKeyRow.user_id == user_id,
                IdempotencyKeyRow.key == key,
            )
        )
        if row is None:
            return None
        return IdempotencyRecord(
            user_id=row.user_id,
            key=row.key,
            action=row.action,
            resource_id=row.resource_id,
            request_hash=row.request_hash,
            response_payload=row.response_payload,
            created_at=row.created_at,
        )

    async def add(self, record: IdempotencyRecord) -> None:
        result = await self._session.execute(
            insert(IdempotencyKeyRow)
            .values(
                user_id=record.user_id,
                key=record.key,
                action=record.action,
                resource_id=record.resource_id,
                request_hash=record.request_hash,
                response_payload=record.response_payload,
                created_at=record.created_at,
            )
            .on_conflict_do_nothing(index_elements=[IdempotencyKeyRow.user_id, IdempotencyKeyRow.key])
            .returning(IdempotencyKeyRow.key)
        )
        if result.scalar_one_or_none() is None:
            raise RepositoryConflictError("La clave de idempotencia ya se uso. Actualiza antes de continuar.")


class SqlAlchemyTreatmentUnitOfWork(TreatmentUnitOfWork):
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
        self._session: AsyncSession | None = None

    async def __aenter__(self) -> "SqlAlchemyTreatmentUnitOfWork":
        self._session = self._session_factory()
        self.treatments = SqlAlchemyTreatmentsRepository(self._session)
        self.doses = SqlAlchemyDosesRepository(self._session)
        self.notification_preferences = SqlAlchemyNotificationPreferencesRepository(self._session)
        self.idempotency = SqlAlchemyIdempotencyRepository(self._session)
        self.local_receipts = SqlAlchemyLocalReceiptsRepository(self._session)
        return self

    async def __aexit__(self, exc_type, exc, traceback) -> None:
        if self._session is None:
            return
        if exc_type is not None:
            await self._session.rollback()
        await self._session.close()

    async def commit(self) -> None:
        if self._session is None:
            raise RuntimeError("El Unit of Work no esta abierto.")
        await self._session.commit()

    async def rollback(self) -> None:
        if self._session is not None:
            await self._session.rollback()


def _treatment_row(value: Treatment) -> TreatmentRow:
    return TreatmentRow(
        id=value.id,
        user_id=value.user_id,
        **_treatment_values(value),
        created_at=value.created_at,
    )


class SqlAlchemyLocalReceiptsRepository(LocalReceiptsRepository):
    def __init__(self, session: AsyncSession):
        self._session = session

    async def list_for_device(self, user_id: str, device_id: str, dose_ids: list[str]) -> dict[str, LocalReceipt]:
        rows = await self._session.scalars(
            select(LocalNotificationReceiptRow).where(
                LocalNotificationReceiptRow.user_id == user_id,
                LocalNotificationReceiptRow.device_id == device_id,
                LocalNotificationReceiptRow.dose_id.in_(dose_ids),
            )
        )
        return {
            row.dose_id: LocalReceipt(**{field: getattr(row, field) for field in LocalReceipt.__dataclass_fields__})
            for row in rows
        }

    async def save(self, receipt: LocalReceipt) -> None:
        values = {field: getattr(receipt, field) for field in LocalReceipt.__dataclass_fields__}
        await self._session.execute(
            insert(LocalNotificationReceiptRow)
            .values(**values)
            .on_conflict_do_update(
                index_elements=["user_id", "dose_id", "device_id"],
                set_={field: values[field] for field in ["claim_token", "lease_expires_at", "sent_at"]},
            )
        )


def _treatment_values(value: Treatment) -> dict:
    return {
        "medicine_name": value.medicine_name,
        "nregistro": value.nregistro,
        "dosage_text": value.dosage_text,
        "instructions": value.instructions,
        "start_date": value.start_date,
        "end_date": value.end_date,
        "frequency_type": value.frequency_type.value,
        "frequency_value": value.frequency_value,
        "times_per_day": value.times_per_day,
        "specific_times": value.specific_times,
        "status": value.status.value,
        "source": value.source.value,
        "reminder_enabled": value.reminder_enabled,
        "reminder_minutes_before": value.reminder_minutes_before,
        "timezone": value.timezone,
        "version": value.version,
        "updated_at": value.updated_at,
    }


def _dose_row(value: Dose) -> DoseRow:
    return DoseRow(id=value.id, user_id=value.user_id, **_dose_values(value), created_at=value.created_at)


def _dose_values(value: Dose) -> dict:
    return {
        "treatment_id": value.treatment_id,
        "medicine_name": value.medicine_name,
        "dosage_text": value.dosage_text,
        "instructions": value.instructions,
        "scheduled_at": value.scheduled_at,
        "status": value.status.value,
        "taken_at": value.taken_at,
        "notes": value.notes,
        "notification_scheduled": value.notification_scheduled,
        "notification_sent": value.notification_sent,
        "notification_sent_at": value.notification_sent_at,
        "version": value.version,
        "updated_at": value.updated_at,
    }


def _to_treatment(row: TreatmentRow) -> Treatment:
    return Treatment(
        id=row.id,
        user_id=row.user_id,
        medicine_name=row.medicine_name,
        nregistro=row.nregistro,
        dosage_text=row.dosage_text,
        instructions=row.instructions,
        start_date=row.start_date,
        end_date=row.end_date,
        frequency_type=FrequencyType(row.frequency_type),
        frequency_value=row.frequency_value,
        times_per_day=row.times_per_day,
        specific_times=row.specific_times or [],
        status=TreatmentStatus(row.status),
        source=TreatmentSource(row.source),
        reminder_enabled=row.reminder_enabled,
        reminder_minutes_before=row.reminder_minutes_before,
        timezone=row.timezone,
        version=row.version,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _to_dose(row: DoseRow) -> Dose:
    return Dose(
        id=row.id,
        user_id=row.user_id,
        treatment_id=row.treatment_id,
        medicine_name=row.medicine_name,
        dosage_text=row.dosage_text,
        instructions=row.instructions,
        scheduled_at=row.scheduled_at,
        status=DoseStatus(row.status),
        taken_at=row.taken_at,
        notes=row.notes,
        notification_scheduled=row.notification_scheduled,
        notification_sent=row.notification_sent,
        notification_sent_at=row.notification_sent_at,
        version=row.version,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )
