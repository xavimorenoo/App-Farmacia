import asyncio
import os
from uuid import uuid4

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.models import CimaDocumentRow
from app.db.session import _normalize_database_url
from app.services import cima_documents


@pytest.mark.asyncio
async def test_concurrent_official_document_cache_writes_use_an_atomic_upsert(monkeypatch):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL activa integracion PostgreSQL.")
    engine = create_async_engine(_normalize_database_url(url))
    factory = async_sessionmaker(engine, expire_on_commit=False)
    registration = "CP7-" + uuid4().hex
    source = "https://cima.aemps.es/cima/p/synthetic.pdf"
    monkeypatch.setattr(cima_documents, "get_session_factory", lambda: factory)

    async def download(_url):
        await asyncio.sleep(0.02)
        return "Documento sintetico de concurrencia, sin informacion medica."

    monkeypatch.setattr(cima_documents, "_download_and_extract", download)
    cima_documents._memory_cache.clear()
    try:
        results = await asyncio.gather(
            *(cima_documents._cached_document_text(registration, "prospecto", source) for _ in range(2))
        )
        assert results[0] == results[1]
        async with factory() as session:
            rows = (
                await session.scalars(select(CimaDocumentRow).where(CimaDocumentRow.nregistro == registration))
            ).all()
            assert len(rows) == 1
            assert rows[0].extracted_text == results[0]
    finally:
        async with factory() as session:
            await session.execute(delete(CimaDocumentRow).where(CimaDocumentRow.nregistro == registration))
            await session.commit()
        cima_documents._memory_cache.clear()
        await engine.dispose()
