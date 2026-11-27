import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete, insert, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.models import PrescriptionItemRow, PrescriptionRow, UserRow
from app.db.session import _normalize_database_url
from app.repositories.prescriptions_repository import PrescriptionConflictError, SqlAlchemyPrescriptionRepository
from app.schemas.receta import PrescriptionItemDraft, PrescriptionOcrDraft, PrescriptionSourceType


@pytest.mark.asyncio
async def test_postgres_confirmation_replay_owner_and_expired_draft_cleanup():
    url = os.getenv("TEST_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL activa integracion PostgreSQL.")
    engine = create_async_engine(_normalize_database_url(url))
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = str(uuid4())
    now = datetime.now(UTC)
    async with engine.begin() as connection:
        definition = await connection.scalar(
            text(
                "SELECT indexdef FROM pg_indexes WHERE tablename = 'prescription_scans' AND indexname = 'ix_prescription_drafts_created_at'"
            )
        )
        assert definition and "created_at" in definition and "draft" in definition
        await connection.execute(
            insert(UserRow).values(
                id=user_id,
                email=f"ocr-{user_id}@example.invalid",
                display_name="Prueba OCR",
                password_hash="not-used",
                role="user",
                timezone="Europe/Madrid",
                is_active=True,
                created_at=now,
                updated_at=now,
            )
        )
    repository = SqlAlchemyPrescriptionRepository(factory, clock=lambda: now)
    draft_id, expired_id = str(uuid4()), str(uuid4())
    draft = PrescriptionOcrDraft(
        draft_id=draft_id,
        source_type=PrescriptionSourceType.pdf,
        ocr_text="RAW FICTICIO",
        items=[PrescriptionItemDraft(nombre_medicamento="No revisado", confidence=0.2)],
        confidence=0.2,
    )
    reviewed = [PrescriptionItemDraft(nombre_medicamento="Revisado", dosis="Dato de prueba", confidence=0.2)]
    try:
        await repository.save_draft(user_id, draft)
        assert await repository.confirm_draft(str(uuid4()), draft_id, reviewed) is None
        confirmed = await repository.confirm_draft(user_id, draft_id, reviewed)
        assert await repository.confirm_draft(user_id, draft_id, reviewed) == confirmed
        with pytest.raises(PrescriptionConflictError):
            await repository.confirm_draft(user_id, draft_id, [reviewed[0].model_copy(update={"dosis": "Otro dato"})])
        async with factory() as session:
            row = await session.get(PrescriptionRow, draft_id)
            assert row.ocr_text is None
            item = await session.scalar(
                select(PrescriptionItemRow).where(PrescriptionItemRow.prescription_id == draft_id)
            )
            assert item.medicine_name == "Revisado"
        await repository.save_draft(user_id, draft.model_copy(update={"draft_id": expired_id}))
        now += timedelta(hours=25)
        assert await repository.purge_expired(user_id) == 1
        assert await repository.confirm_draft(user_id, expired_id, reviewed) is None
        assert await repository.is_confirmed(user_id, draft_id)
        async with factory() as session:
            assert await session.get(PrescriptionRow, expired_id) is None
            assert (
                await session.scalar(
                    select(PrescriptionItemRow.id).where(PrescriptionItemRow.prescription_id == expired_id)
                )
                is None
            )
    finally:
        async with engine.begin() as connection:
            await connection.execute(delete(UserRow).where(UserRow.id == user_id))
        await engine.dispose()
