"""Compatibilidad para tests antiguos; la aplicacion usa PrescriptionRepository."""

import asyncio
from datetime import UTC, datetime

from app.repositories.prescriptions_repository import InMemoryPrescriptionRepository
from app.schemas.receta import PrescriptionItemDraft, PrescriptionOcrDraft


memory_prescription_repository = InMemoryPrescriptionRepository()
LEGACY_USER_ID = "legacy-test-user"


def save_draft(draft: PrescriptionOcrDraft) -> PrescriptionOcrDraft:
    memory_prescription_repository.drafts[(LEGACY_USER_ID, draft.draft_id)] = draft
    memory_prescription_repository.created_at[(LEGACY_USER_ID, draft.draft_id)] = datetime.now(UTC)
    return draft


def confirm_draft(draft_id: str, items: list[PrescriptionItemDraft]):
    return asyncio.run(memory_prescription_repository.confirm_draft(LEGACY_USER_ID, draft_id, items))


def count_confirmed_scans() -> int:
    return memory_prescription_repository.count_confirmed()


def clear_repository() -> None:
    memory_prescription_repository.clear()
