import asyncio
import hashlib
from functools import lru_cache
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.db.session import _normalize_database_url


ROOT = Path(__file__).resolve().parents[3]
BASELINE_REVISION = "20261019_0006"
BASELINE_HASH = "85a873fa08e5f7ea9e55a16a9649ee9e06a6993f0e7e3925f0509f5c6f0ed643"
MIGRATION_LOCK = 1301931373


def configuration(url=None, connection=None):
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    config.attributes.update(database_url=url, connection=connection)
    return config


@lru_cache
def expected_revision():
    return ScriptDirectory.from_config(configuration()).get_current_head()


def baseline_sql():
    sql = (ROOT / "alembic" / "baselines" / f"{BASELINE_REVISION}.sql").read_text(encoding="utf-8")
    if hashlib.sha256(sql.encode()).hexdigest() != BASELINE_HASH:
        raise RuntimeError("La instantanea de esquema no coincide con la version revisada.")
    return sql


async def migrate_database(url):
    if not url or not url.startswith(("postgresql://", "postgresql+asyncpg://")):
        raise RuntimeError("Las migraciones requieren PostgreSQL configurado.")
    engine = create_async_engine(
        _normalize_database_url(url),
        poolclass=NullPool,
        hide_parameters=True,
        connect_args={
            "timeout": 5,
            "command_timeout": 120,
            "server_settings": {"search_path": "public", "lock_timeout": "5000"},
        },
    )
    try:
        async with engine.connect() as connection:
            async with asyncio.timeout(30):
                while not await connection.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": MIGRATION_LOCK}):
                    await asyncio.sleep(0.2)
            await connection.commit()
            try:
                async with connection.begin():
                    tables = await connection.run_sync(lambda sync: inspect(sync).get_table_names())
                    if not tables:
                        # A fixed, reviewed snapshot replaces the legacy live-model baseline.
                        raw = await connection.get_raw_connection()
                        await raw.driver_connection.execute(baseline_sql())
                        await connection.run_sync(
                            lambda sync: command.stamp(configuration(url, sync), BASELINE_REVISION)
                        )
                    elif "alembic_version" not in tables:
                        raise RuntimeError(
                            "Esquema existente sin revision: se requiere revision manual, no stamp automatico."
                        )
                    elif not await connection.scalar(text("SELECT version_num FROM alembic_version")):
                        raise RuntimeError("Esquema sin revision valida: se requiere revision manual.")
                    await connection.run_sync(lambda sync: command.upgrade(configuration(url, sync), "head"))
            finally:
                await connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": MIGRATION_LOCK})
                await connection.commit()
    finally:
        await engine.dispose()
