"""Migration roundtrip in a newly created disposable database, never in the configured DB."""

import asyncio
import os
import subprocess
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import insert, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.application.treatments.service import TreatmentApplicationService
from app.db.models import DoseRow, NotificationDeliveryRow, PushSubscriptionRow, UserRow
from app.db.session import _normalize_database_url
from app.infrastructure.persistence.sqlalchemy.treatments import SqlAlchemyTreatmentUnitOfWork
from test_calendar_regressions import payload


@pytest.mark.skipif(
    os.getenv("RUN_MIGRATION_TESTS") != "1", reason="RUN_MIGRATION_TESTS=1 y permiso CREATE DATABASE requeridos."
)
def test_account_migration_preserves_legacy_subscriptions_and_clinical_rows():
    configured = os.getenv("TEST_DATABASE_URL")
    if not configured:
        pytest.skip("Define TEST_DATABASE_URL para la prueba desechable.")
    name = f"app_medica_auth_migration_{uuid4().hex}"
    admin_url = _normalize_database_url(configured)
    target = make_url(admin_url).set(database=name).render_as_string(hide_password=False)

    async def database(create):
        engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
        try:
            async with engine.connect() as connection:
                await connection.execute(
                    text(f'CREATE DATABASE "{name}"' if create else f'DROP DATABASE "{name}" WITH (FORCE)')
                )
        finally:
            await engine.dispose()

    def migrate(*args):
        env = {**os.environ, "DATABASE_URL": target}
        result = subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=Path(__file__).parents[1],
            env=env,
            capture_output=True,
            timeout=60,
        )
        assert result.returncode == 0, "Fallo en migracion de base desechable; no se imprime configuracion privada."

    async def seed():
        engine = create_async_engine(target)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        user, subscription = str(uuid4()), str(uuid4())
        now = datetime(2030, 1, 1, 12, tzinfo=UTC)
        try:
            async with engine.begin() as connection:
                await connection.execute(
                    insert(UserRow).values(
                        id=user,
                        email=f"{user}@example.invalid",
                        display_name="Synthetic",
                        password_hash="unused",
                        role="user",
                        timezone="UTC",
                        is_active=True,
                        created_at=now,
                        updated_at=now,
                    )
                )
                await connection.execute(
                    insert(PushSubscriptionRow).values(
                        id=subscription,
                        user_id=user,
                        endpoint=f"https://fcm.googleapis.com/send/{subscription}",
                        p256dh="unused",
                        auth="unused",
                        created_at=now,
                        last_used_at=now,
                    )
                )
            service = TreatmentApplicationService(lambda: SqlAlchemyTreatmentUnitOfWork(sessions), clock=lambda: now)
            created = await service.create_treatment(
                payload(start_date=date(2030, 1, 1), end_date=date(2030, 1, 1), specific_times=["13:00"]), user
            )
            dose = created.doses[0]
            async with engine.begin() as connection:
                await connection.execute(
                    insert(NotificationDeliveryRow).values(
                        id=str(uuid4()),
                        user_id=user,
                        dose_id=dose.id,
                        subscription_id=subscription,
                        status="retry",
                        attempted_at=now,
                        error="synthetic-legacy-error",
                    )
                )
            return dose.id, dose.version, dose.scheduled_at
        finally:
            await engine.dispose()

    async def verify(expected):
        engine = create_async_engine(target)
        try:
            async with async_sessionmaker(engine)() as session:
                dose = await session.get(DoseRow, expected[0])
                assert (dose.id, dose.version, dose.scheduled_at) == expected
                delivery = await session.scalar(select(NotificationDeliveryRow))
                assert (
                    delivery.status == "retry"
                    and delivery.attempt_count == 0
                    and delivery.error == "synthetic-legacy-error"
                )
                legacy = await session.scalar(select(PushSubscriptionRow))
                assert legacy is not None and legacy.session_id is None
                assert (
                    await session.execute(text("SELECT version_num FROM alembic_version"))
                ).scalar_one() == "20261019_0006"
        finally:
            await engine.dispose()

    asyncio.run(database(True))
    try:
        migrate("upgrade", "20261019_0006")
        expected = asyncio.run(seed())
        migrate("downgrade", "20261016_0005")
        migrate("upgrade", "20261019_0006")
        asyncio.run(verify(expected))
    finally:
        asyncio.run(database(False))
