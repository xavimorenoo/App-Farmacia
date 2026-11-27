import pytest
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

from pdf_fixtures import synthetic_pdf

from app.schemas.medicamento import Medicamento
from app.services import cima_documents
from app.services.cima_documents import OfficialDocumentError, get_official_excerpt


@pytest.mark.asyncio
async def test_official_excerpt_accepts_pydantic_http_url(monkeypatch):
    async def fake_medicine(_nregistro: str):
        return Medicamento(
            nregistro="80298",
            nombre="Medicamento oficial",
            prospecto_url="https://cima.aemps.es/cima/pdfs/es/p/80298/P_80298.pdf",
        )

    async def fake_document(_nregistro: str, _document_type: str, source_url: str):
        assert isinstance(source_url, str)
        return "La dosis indicada figura en este fragmento oficial suficientemente largo para su busqueda."

    monkeypatch.setattr(cima_documents, "buscar_medicamento_por_nregistro", fake_medicine)
    monkeypatch.setattr(cima_documents, "_cached_document_text", fake_document)

    result = await get_official_excerpt("80298", "prospecto", "dosis")

    assert result["source_url"].startswith("https://cima.aemps.es/")
    assert result["excerpts"]


def test_official_documents_reject_non_aemps_hosts():
    with pytest.raises(OfficialDocumentError):
        cima_documents._validate_source_url("https://localhost/internal.pdf")


@pytest.mark.parametrize(
    "url",
    [
        "http://cima.aemps.es/a.pdf",
        "https://cima.aemps.es.evil.test/a.pdf",
        "https://user@cima.aemps.es/a.pdf",
        "https://cima.aemps.es:8080/a.pdf",
        "https://cima.aemps.es:broken/a.pdf",
        "https://cima.aemps.es/\na.pdf",
    ],
)
def test_official_url_rejects_unsafe_schemes_credentials_ports_and_controls(url):
    with pytest.raises(OfficialDocumentError):
        cima_documents._validate_source_url(url)


def test_html_extraction_does_not_include_executable_or_style_text():
    text = cima_documents._extract_document_text(
        b"<script>untrusted script</script><style>hidden text</style><p>Texto oficial de prueba.</p>",
        "text/html; charset=utf-8",
    )
    assert text == "Texto oficial de prueba."
    with pytest.raises(OfficialDocumentError):
        cima_documents._extract_document_text(b"not pdf", "application/pdf")
    with pytest.raises(OfficialDocumentError):
        cima_documents._extract_document_text(b"<html>not accepted</html>", "application/octet-stream")


@pytest.mark.asyncio
async def test_document_cache_expires_and_changed_urls_are_not_reused(monkeypatch):
    cima_documents._memory_cache.clear()
    now = datetime(2026, 10, 15, tzinfo=UTC)
    monkeypatch.setattr(cima_documents, "_now", lambda: now)
    monkeypatch.setattr(cima_documents, "get_session_factory", lambda: None)
    download = AsyncMock(side_effect=["first text", "updated text", "changed URL text"])
    monkeypatch.setattr(cima_documents, "_download_and_extract", download)
    url = "https://cima.aemps.es/cima/p/123.pdf"
    try:
        assert await cima_documents._cached_document_text("123", "prospecto", url) == "first text"
        assert await cima_documents._cached_document_text("123", "prospecto", url) == "first text"
        now += timedelta(hours=25)
        assert await cima_documents._cached_document_text("123", "prospecto", url) == "updated text"
        assert await cima_documents._cached_document_text("123", "prospecto", url + "?revision=2") == "changed URL text"
        assert download.await_count == 3
    finally:
        cima_documents._memory_cache.clear()


def test_document_cache_is_bounded_and_pdf_is_not_silently_truncated():
    cima_documents._memory_cache.clear()
    for index in range(cima_documents.DOCUMENT_CACHE_SIZE + 1):
        cima_documents._remember_document(
            (str(index), "prospecto"), "https://cima.aemps.es/p.pdf", "synthetic text", datetime.now(UTC)
        )
    assert len(cima_documents._memory_cache) == cima_documents.DOCUMENT_CACHE_SIZE
    cima_documents._memory_cache.clear()
    with pytest.raises(OfficialDocumentError, match="80 paginas"):
        cima_documents._extract_document_text(synthetic_pdf([[]] * 81), "application/pdf")


def test_pdf_keeps_wrapped_sentences_in_one_excerpt():
    content = synthetic_pdf(
        [
            [
                (45, 782, "La instrucción ficticia indica que no\nse debe omitir la condición de este ejemplo."),
                (45, 710, "Este párrafo separado solo describe el contexto de la prueba."),
            ]
        ]
    )
    text = cima_documents._extract_document_text(content, "application/pdf")
    assert text.split("\n\n") == [
        "La instrucción ficticia indica que no\nse debe omitir la condición de este ejemplo.",
        "Este párrafo separado solo describe el contexto de la prueba.",
    ]
    assert cima_documents._rank_excerpts(text, "instrucción") == [
        "La instrucción ficticia indica que no se debe omitir la condición de este ejemplo."
    ]


def test_pdf_rejects_missing_text_encryption_and_text_over_limit(monkeypatch):
    with pytest.raises(OfficialDocumentError, match="no tiene texto"):
        cima_documents._extract_document_text(synthetic_pdf([[]]), "application/pdf")
    with pytest.raises(OfficialDocumentError, match="protegido"):
        cima_documents._extract_document_text(synthetic_pdf([[]], password="fixture-user"), "application/pdf")
    monkeypatch.setattr(cima_documents, "MAX_DOCUMENT_CHARS", 20)
    content = synthetic_pdf([[(45, 782, "Ejemplo de texto que supera el límite.")]])
    with pytest.raises(OfficialDocumentError, match="supera el limite"):
        cima_documents._extract_document_text(content, "application/pdf")


@pytest.mark.asyncio
async def test_a_cache_database_failure_does_not_discard_an_official_download(monkeypatch):
    from contextlib import asynccontextmanager
    from sqlalchemy.exc import SQLAlchemyError

    session = AsyncMock()
    session.scalar.side_effect = SQLAlchemyError("private SQL details")
    session.execute.side_effect = SQLAlchemyError("private SQL details")

    @asynccontextmanager
    async def factory():
        yield session

    monkeypatch.setattr(cima_documents, "get_session_factory", lambda: factory)
    monkeypatch.setattr(cima_documents, "_download_and_extract", AsyncMock(return_value="Official synthetic text"))
    cima_documents._memory_cache.clear()
    try:
        text = await cima_documents._cached_document_text("test-outage", "prospecto", "https://cima.aemps.es/p.pdf")
        assert text == "Official synthetic text"
        session.rollback.assert_awaited_once()
    finally:
        cima_documents._memory_cache.clear()
