import asyncio
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import delete, insert
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.application.treatments.service import TreatmentApplicationService, TreatmentConflictError
from app.db.models import UserRow
from app.db.session import _normalize_database_url
from app.domain.treatments.entities import TreatmentStatus
from app.infrastructure.persistence.sqlalchemy.treatments import SqlAlchemyTreatmentUnitOfWork
from test_calendar_regressions import payload


@pytest_asyncio.fixture
async def postgres_calendar():
    url = os.getenv("TEST_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not url:
        pytest.skip("Define TEST_DATABASE_URL para ejecutar concurrencia PostgreSQL.")
    engine = create_async_engine(_normalize_database_url(url))
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    user = str(uuid4())
    now = datetime(2030, 1, 1, tzinfo=UTC)
    async with engine.begin() as connection:
        await connection.execute(
            insert(UserRow).values(
                id=user,
                email=f"calendar-{user}@example.invalid",
                display_name="Prueba sintetica",
                password_hash="not-used",
                role="user",
                timezone="Europe/Madrid",
                is_active=True,
                created_at=now,
                updated_at=now,
            )
        )
    service = TreatmentApplicationService(lambda: SqlAlchemyTreatmentUnitOfWork(sessions), clock=lambda: now)
    try:
        yield service, user
    finally:
        async with engine.begin() as connection:
            await connection.execute(delete(UserRow).where(UserRow.id == user))
        await engine.dispose()


@pytest.mark.asyncio
async def test_concurrent_schedule_edits_allow_only_one_expected_version(postgres_calendar):
    service, user = postgres_calendar
    created = await service.create_treatment(payload(), user)
    results = await asyncio.gather(
        *[
            service.update_treatment(created.treatment.id, {"specific_times": times}, user, 1)
            for times in [["07:00"], ["09:00"]]
        ],
        return_exceptions=True,
    )
    assert sum(isinstance(result, TreatmentConflictError) for result in results) == 1
    doses = await service.list_doses_for_treatment(created.treatment.id, user)
    assert len(doses) == 2 and len({dose.scheduled_at for dose in doses}) == 2
    assert (await service.get_treatment(created.treatment.id, user)).version == 2


@pytest.mark.asyncio
async def test_simultaneous_replay_is_exactly_once(postgres_calendar):
    service, user = postgres_calendar
    created = await service.create_treatment(payload(), user)
    dose = created.doses[0]
    results = await asyncio.gather(
        *[
            service.mark_dose(dose.id, "taken", user, notes=None, expected_version=1, idempotency_key="same-request")
            for _ in range(3)
        ]
    )
    assert results[0] == results[1] == results[2]
    saved = (await service.list_doses_for_treatment(created.treatment.id, user))[0]
    assert saved.version == 2 and saved.status == "taken"


@pytest.mark.asyncio
async def test_simultaneous_dose_actions_reject_stale_version(postgres_calendar):
    service, user = postgres_calendar
    created = await service.create_treatment(payload(), user)
    results = await asyncio.gather(
        *[
            service.mark_dose(created.doses[0].id, action, user, notes=None, expected_version=1, idempotency_key=action)
            for action in ["taken", "skipped"]
        ],
        return_exceptions=True,
    )
    assert sum(isinstance(result, TreatmentConflictError) for result in results) == 1
    assert (await service.list_doses_for_treatment(created.treatment.id, user))[0].version == 2


@pytest.mark.asyncio
async def test_key_collision_across_treatments_rolls_back_losing_action(postgres_calendar):
    service, user = postgres_calendar
    treatments = [await service.create_treatment(payload(), user) for _ in range(2)]
    results = await asyncio.gather(
        *[
            service.mark_dose(
                item.doses[0].id, "taken", user, notes=None, expected_version=1, idempotency_key="collision"
            )
            for item in treatments
        ],
        return_exceptions=True,
    )
    assert sum(isinstance(result, TreatmentConflictError) for result in results) == 1
    doses = [(await service.list_doses_for_treatment(item.treatment.id, user))[0] for item in treatments]
    assert sorted(dose.version for dose in doses) == [1, 2]
    assert sorted(dose.status.value for dose in doses) == ["pending", "taken"]


@pytest.mark.asyncio
async def test_pause_racing_with_taken_never_deletes_confirmed_history(postgres_calendar):
    service, user = postgres_calendar
    created = await service.create_treatment(payload(), user)
    results = await asyncio.gather(
        service.mark_dose(created.doses[0].id, "taken", user, notes=None, expected_version=1, idempotency_key="mark"),
        service.update_treatment(created.treatment.id, {"status": TreatmentStatus.paused}, user, 1),
    )
    doses = await service.list_doses_for_treatment(created.treatment.id, user)
    if results[0] is not None:
        assert [dose.id for dose in doses] == [created.doses[0].id]
        assert doses[0].status == "taken"
    else:
        assert doses == []
    assert await service.list_upcoming_doses(user) == []


@pytest.mark.asyncio
async def test_stale_delete_cannot_remove_a_remotely_edited_treatment(postgres_calendar):
    service, user = postgres_calendar
    created = await service.create_treatment(payload(), user)
    await service.update_treatment(created.treatment.id, {"instructions": "Revisado"}, user, 1)
    with pytest.raises(TreatmentConflictError):
        await service.delete_treatment(created.treatment.id, user, 1)
    assert len(await service.list_doses_for_treatment(created.treatment.id, user)) == 4
    assert await service.delete_treatment(created.treatment.id, user, 2)
    assert await service.list_doses_for_treatment(created.treatment.id, user) == []
