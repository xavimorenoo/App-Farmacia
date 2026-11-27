from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import UTC, datetime, timedelta
from collections.abc import Callable
import json
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import selectinload

from app.db.models import PrescriptionItemRow, PrescriptionRow
from app.schemas.receta import (
    ManualReviewStatus,
    PrescriptionConfirmResponse,
    PrescriptionConfirmedItem,
    PrescriptionItemDraft,
    PrescriptionOcrDraft,
)

DRAFT_TTL = timedelta(hours=24)


class PrescriptionConflictError(ValueError):
    pass


def _same_items(first, second) -> bool:
    return sorted(json.dumps(item.model_dump(), sort_keys=True) for item in first) == sorted(
        json.dumps(item.model_dump(), sort_keys=True) for item in second
    )


def _reviewed_items(items) -> list[PrescriptionConfirmedItem]:
    if not items or len(items) > 20:
        raise ValueError("Debes revisar entre 1 y 20 medicamentos.")
    return [PrescriptionConfirmedItem.model_validate(item.model_dump()) for item in items]


class PrescriptionRepository(ABC):
    @abstractmethod
    async def save_draft(self, user_id: str, draft: PrescriptionOcrDraft) -> PrescriptionOcrDraft: ...

    @abstractmethod
    async def confirm_draft(
        self, user_id: str, draft_id: str, items: list[PrescriptionItemDraft]
    ) -> PrescriptionConfirmResponse | None: ...

    @abstractmethod
    async def is_confirmed(self, user_id: str, draft_id: str) -> bool: ...

    @abstractmethod
    async def purge_expired(self, user_id: str | None = None) -> int: ...


class InMemoryPrescriptionRepository(PrescriptionRepository):
    def delete_user(self, user_id: str) -> None:
        for values in (self.drafts, self.created_at, self.confirmed):
            for key in list(values):
                if key[0] == user_id:
                    del values[key]

    def __init__(self, *, clock: Callable[[], datetime] | None = None) -> None:
        self.clock = clock or (lambda: datetime.now(UTC))
        self.drafts: dict[tuple[str, str], PrescriptionOcrDraft] = {}
        self.created_at: dict[tuple[str, str], datetime] = {}
        self.confirmed: dict[tuple[str, str], PrescriptionConfirmResponse] = {}

    async def save_draft(self, user_id: str, draft: PrescriptionOcrDraft) -> PrescriptionOcrDraft:
        self._purge_expired(user_id)
        self.drafts[(user_id, draft.draft_id)] = draft
        self.created_at[(user_id, draft.draft_id)] = self.clock()
        return draft

    def _purge_expired(self, user_id: str | None) -> int:
        count = 0
        for key, draft in list(self.drafts.items()):
            if (
                (user_id is None or key[0] == user_id)
                and draft.manual_review_status == ManualReviewStatus.draft
                and self.created_at.get(key, datetime.min.replace(tzinfo=UTC)) < self.clock() - DRAFT_TTL
            ):
                del self.drafts[key]
                self.created_at.pop(key, None)
                count += 1
        return count

    async def purge_expired(self, user_id: str | None = None) -> int:
        return self._purge_expired(user_id)

    async def confirm_draft(
        self, user_id: str, draft_id: str, items: list[PrescriptionItemDraft]
    ) -> PrescriptionConfirmResponse | None:
        items = _reviewed_items(items)
        self._purge_expired(user_id)
        draft = self.drafts.get((user_id, draft_id))
        if draft is None:
            return None
        previous = self.confirmed.get((user_id, draft_id))
        if previous:
            if not _same_items(previous.items, items):
                raise PrescriptionConflictError(
                    "Esta receta ya fue confirmada. Crea un borrador nuevo para corregirla."
                )
            return previous
        confirmed = PrescriptionConfirmResponse(
            scan_id=draft_id,
            draft_id=draft_id,
            items=items,
            manual_review_status=ManualReviewStatus.confirmed,
        )
        self.confirmed[(user_id, draft_id)] = confirmed
        self.drafts[(user_id, draft_id)] = draft.model_copy(
            update={"ocr_text": "", "items": items, "manual_review_status": ManualReviewStatus.confirmed}
        )
        return confirmed

    async def is_confirmed(self, user_id: str, draft_id: str) -> bool:
        return (user_id, draft_id) in self.confirmed

    def clear(self) -> None:
        self.drafts.clear()
        self.created_at.clear()
        self.confirmed.clear()

    def count_confirmed(self) -> int:
        return len(self.confirmed)


class SqlAlchemyPrescriptionRepository(PrescriptionRepository):
    def __init__(self, session_factory: async_sessionmaker, *, clock: Callable[[], datetime] | None = None) -> None:
        self.session_factory = session_factory
        self.clock = clock or (lambda: datetime.now(UTC))

    async def _purge_expired(self, session, user_id: str | None) -> int:
        statement = delete(PrescriptionRow).where(
            PrescriptionRow.manual_review_status == ManualReviewStatus.draft.value,
            PrescriptionRow.created_at < self.clock() - DRAFT_TTL,
        )
        if user_id is not None:
            statement = statement.where(PrescriptionRow.user_id == user_id)
        result = await session.execute(statement)
        return result.rowcount

    async def purge_expired(self, user_id: str | None = None) -> int:
        async with self.session_factory() as session:
            count = await self._purge_expired(session, user_id)
            await session.commit()
            return count

    async def save_draft(self, user_id: str, draft: PrescriptionOcrDraft) -> PrescriptionOcrDraft:
        async with self.session_factory() as session:
            await self._purge_expired(session, user_id)
            row = PrescriptionRow(
                id=draft.draft_id,
                user_id=user_id,
                source_type=draft.source_type.value,
                ocr_text=draft.ocr_text,
                confidence=draft.confidence,
                manual_review_status=draft.manual_review_status.value,
                warnings=draft.warnings,
                created_at=self.clock(),
                confirmed_at=None,
            )
            row.items = [_item_row(draft.draft_id, item) for item in draft.items]
            session.add(row)
            await session.commit()
        return draft

    async def confirm_draft(
        self, user_id: str, draft_id: str, items: list[PrescriptionItemDraft]
    ) -> PrescriptionConfirmResponse | None:
        items = _reviewed_items(items)
        async with self.session_factory() as session:
            await self._purge_expired(session, user_id)
            row = await session.scalar(
                select(PrescriptionRow)
                .options(selectinload(PrescriptionRow.items))
                .where(PrescriptionRow.id == draft_id, PrescriptionRow.user_id == user_id)
                .with_for_update()
            )
            if row is None:
                await session.commit()
                return None
            if row.manual_review_status == ManualReviewStatus.confirmed.value:
                previous = [
                    PrescriptionItemDraft(
                        nombre_medicamento=item.medicine_name,
                        dosis=item.dosage,
                        frecuencia=item.frequency,
                        duracion=item.duration,
                        instrucciones=item.instructions,
                        confidence=item.confidence,
                    )
                    for item in row.items
                ]
                if not _same_items(previous, items):
                    raise PrescriptionConflictError(
                        "Esta receta ya fue confirmada. Crea un borrador nuevo para corregirla."
                    )
                await session.commit()
                return PrescriptionConfirmResponse(scan_id=draft_id, draft_id=draft_id, items=items)
            await session.execute(delete(PrescriptionItemRow).where(PrescriptionItemRow.prescription_id == draft_id))
            row.items = [_item_row(draft_id, item) for item in items]
            row.manual_review_status = ManualReviewStatus.confirmed.value
            row.confirmed_at = self.clock()
            row.ocr_text = None
            await session.commit()
        return PrescriptionConfirmResponse(
            scan_id=draft_id,
            draft_id=draft_id,
            items=items,
            manual_review_status=ManualReviewStatus.confirmed,
        )

    async def is_confirmed(self, user_id: str, draft_id: str) -> bool:
        async with self.session_factory() as session:
            return (
                await session.scalar(
                    select(PrescriptionRow.id).where(
                        PrescriptionRow.id == draft_id,
                        PrescriptionRow.user_id == user_id,
                        PrescriptionRow.manual_review_status == ManualReviewStatus.confirmed.value,
                    )
                )
                is not None
            )


def _item_row(prescription_id: str, item: PrescriptionItemDraft) -> PrescriptionItemRow:
    return PrescriptionItemRow(
        id=str(uuid4()),
        prescription_id=prescription_id,
        medicine_name=item.nombre_medicamento,
        dosage=item.dosis,
        frequency=item.frecuencia,
        duration=item.duracion,
        instructions=item.instrucciones,
        confidence=item.confidence,
    )
