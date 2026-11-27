import os
from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.application.treatments.service import TreatmentApplicationService, TreatmentInput
from app.db.models import TreatmentRow, UserRow
from app.db.session import _normalize_database_url
from app.domain.treatments.entities import FrequencyType, TreatmentSource, TreatmentStatus
from app.infrastructure.persistence.sqlalchemy.treatments import SqlAlchemyTreatmentUnitOfWork


@pytest.mark.asyncio
async def test_postgres_rolls_back_treatment_when_generated_doses_violate_a_constraint():
    database_url = os.getenv("TEST_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("Define TEST_DATABASE_URL para ejecutar la prueba PostgreSQL.")

    engine = create_async_engine(_normalize_database_url(database_url), pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = str(uuid4())
    now = datetime.now(UTC)
    async with engine.begin() as connection:
        await connection.execute(
            insert(UserRow).values(
                id=user_id,
                email=f"checkpoint-{user_id}@example.invalid",
                display_name="Checkpoint",
                password_hash="not-used",
                role="user",
                timezone="Europe/Madrid",
                is_active=True,
                created_at=now,
                updated_at=now,
            )
        )

    service = TreatmentApplicationService(
        lambda: SqlAlchemyTreatmentUnitOfWork(session_factory),
        clock=lambda: now,
        id_factory=lambda: "duplicate-generated-id",
    )
    payload = TreatmentInput(
        medicine_name="Medicamento de prueba",
        nregistro=None,
        dosage_text="1 comprimido",
        instructions=None,
        start_date=date(2030, 1, 2),
        end_date=date(2030, 1, 2),
        frequency_type=FrequencyType.specific_times,
        frequency_value=None,
        times_per_day=None,
        specific_times=["08:00", "20:00"],
        status=TreatmentStatus.active,
        source=TreatmentSource.manual,
        reminder_enabled=False,
        reminder_minutes_before=10,
        timezone="Europe/Madrid",
    )

    try:
        with pytest.raises(IntegrityError):
            await service.create_treatment(payload, user_id)

        async with session_factory() as session:
            count = await session.scalar(
                select(func.count()).select_from(TreatmentRow).where(TreatmentRow.user_id == user_id)
            )
            assert count == 0
    finally:
        async with engine.begin() as connection:
            await connection.execute(delete(UserRow).where(UserRow.id == user_id))
        await engine.dispose()
