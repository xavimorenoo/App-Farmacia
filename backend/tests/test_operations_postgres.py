import asyncio
import os
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from app.api.operations import database_ready
from app.infrastructure.operations import migrations
from app.infrastructure.operations.migrations import baseline_sql, migrate_database, expected_revision, configuration


@pytest_asyncio.fixture
async def disposable_database():
    configured = os.getenv("TEST_DATABASE_URL")
    if not configured:
        pytest.skip("TEST_DATABASE_URL desechable requerido.")
    name = f"app_medica_test_ops_{uuid4().hex}"
    admin = create_async_engine(configured, isolation_level="AUTOCOMMIT")
    target = make_url(configured).set(database=name).render_as_string(hide_password=False)
    async with admin.connect() as connection:
        await connection.execute(text(f'CREATE DATABASE "{name}"'))
    try:
        yield target
    finally:
        async with admin.connect() as connection:
            await connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        await admin.dispose()


@pytest.mark.asyncio
async def test_frozen_baseline_concurrent_startup_and_existing_data_preserved(disposable_database):
    url = disposable_database
    assert "CREATE TABLE users" in baseline_sql()
    await asyncio.gather(migrate_database(url), migrate_database(url))
    engine = create_async_engine(url)
    try:
        assert await database_ready(engine)
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO users (id,email,display_name,password_hash,role,timezone,is_active,created_at,updated_at) VALUES ('synthetic','synthetic@example.invalid','PRIVATE-SYNTHETIC','unused','user','UTC',true,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"
                )
            )
            await connection.run_sync(lambda sync: command.downgrade(configuration(url, sync), "20261016_0005"))
        assert not await database_ready(engine)
        await migrate_database(url)
        async with engine.connect() as connection:
            assert await connection.scalar(text("SELECT count(*) FROM users")) == 1
            assert await connection.scalar(text("SELECT version_num FROM alembic_version")) == expected_revision()
            from app.db.base import Base
            import app.db.models  # noqa: F401 - registers SQLAlchemy table metadata

            actual = await connection.run_sync(lambda sync: set(inspect(sync).get_table_names()))
            assert actual == set(Base.metadata.tables) | {"alembic_version"}
            assert (
                await connection.run_sync(
                    lambda sync: compare_metadata(MigrationContext.configure(sync), Base.metadata)
                )
                == []
            )
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_unknown_unversioned_schema_is_not_stamped_or_modified(disposable_database):
    engine = create_async_engine(disposable_database)
    try:
        async with engine.begin() as connection:
            await connection.execute(text("CREATE TABLE unversioned (id integer)"))
        with pytest.raises(RuntimeError, match="sin revision"):
            await migrate_database(disposable_database)
        assert not await database_ready(engine)
        async with engine.connect() as connection:
            assert await connection.run_sync(lambda sync: inspect(sync).get_table_names()) == ["unversioned"]
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_readiness_detects_schema_revision_mismatch_without_details(disposable_database):
    await migrate_database(disposable_database)
    engine = create_async_engine(disposable_database)
    try:
        async with engine.begin() as connection:
            await connection.execute(text("UPDATE alembic_version SET version_num='unknown'"))
        assert not await database_ready(engine)
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_failed_bootstrap_rolls_back_all_ddl_and_releases_the_lock(disposable_database, monkeypatch):
    import asyncpg

    original = migrations.baseline_sql
    monkeypatch.setattr(
        migrations,
        "baseline_sql",
        lambda: "CREATE TABLE partial_bootstrap (id integer); SELECT unknown_bootstrap_function();",
    )
    with pytest.raises(asyncpg.PostgresError):
        await migrate_database(disposable_database)
    engine = create_async_engine(disposable_database)
    try:
        async with engine.connect() as connection:
            assert await connection.run_sync(lambda sync: inspect(sync).get_table_names()) == []
    finally:
        await engine.dispose()
    monkeypatch.setattr(migrations, "baseline_sql", original)
    await migrate_database(disposable_database)
