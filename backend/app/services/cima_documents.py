from __future__ import annotations

import asyncio
import hashlib
import re
import unicodedata
from collections import OrderedDict
from contextlib import closing
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser
from urllib.parse import urljoin
from uuid import uuid4

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app.db.models import CimaDocumentRow
from app.db.session import get_session_factory
from app.infrastructure.documents.pdf import ProtectedPdfError, open_pdf, text_paragraphs
from app.services.cima_client import buscar_medicamento_por_nregistro, get_timeout_seconds
from app.services.cima_http import retry_official_get
from app.services.cima_urls import is_official_document_url


class OfficialDocumentError(RuntimeError):
    pass


_memory_cache: OrderedDict[tuple[str, str], tuple[str, str, datetime]] = OrderedDict()
DOCUMENT_TTL = timedelta(hours=24)
DOCUMENT_CACHE_SIZE = 16
MAX_DOCUMENT_CHARS = 2_000_000
PDF_PAGE_LIMIT_ERROR = "El documento oficial esta protegido o supera 80 paginas; consulta el enlace original."
PDF_TEXT_LIMIT_ERROR = "El documento oficial no tiene texto util o supera el limite; consulta el enlace original."


def _document_hash(text):
    # Version extraction without changing schema or repurposing document_type.
    return hashlib.sha256(("paragraphs-v3\0" + text).encode("utf-8")).hexdigest()


def _now():
    return datetime.now(UTC)


def _remember_document(key, source_url, text, fetched_at):
    _memory_cache[key] = (source_url, text, fetched_at)
    _memory_cache.move_to_end(key)
    while len(_memory_cache) > DOCUMENT_CACHE_SIZE:
        _memory_cache.popitem(last=False)


async def get_official_excerpt(nregistro: str, document_type: str, query: str) -> dict[str, object]:
    if document_type not in {"prospecto", "ficha_tecnica"}:
        raise OfficialDocumentError("Tipo de documento no permitido.")
    medicine = await buscar_medicamento_por_nregistro(nregistro)
    if medicine is None:
        raise OfficialDocumentError("Medicamento no encontrado en CIMA/AEMPS.")
    source = medicine.prospecto_url if document_type == "prospecto" else medicine.ficha_tecnica_url
    if not source:
        raise OfficialDocumentError("CIMA/AEMPS no ofrece ese documento para el medicamento.")
    source_url = str(source)
    _validate_source_url(source_url)
    text = await _cached_document_text(nregistro, document_type, source_url)
    excerpts = _rank_excerpts(text, query)
    if not excerpts:
        raise OfficialDocumentError("No se encontro informacion relevante en el documento oficial.")
    return {
        "nregistro": nregistro,
        "medicine_name": medicine.nombre,
        "document_type": document_type,
        "excerpts": excerpts,
        "source_url": source_url,
        "retrieved_at": _now().isoformat(),
        "document_fetched_at": _memory_cache[(nregistro, document_type)][2].isoformat()
        if (nregistro, document_type) in _memory_cache
        else None,
    }


async def _cached_document_text(nregistro: str, document_type: str, source_url: str) -> str:
    key = (nregistro, document_type)
    _validate_source_url(source_url)
    cached = _memory_cache.get(key)
    if cached and _now() - DOCUMENT_TTL < cached[2] <= _now() and cached[0] == source_url:
        _memory_cache.move_to_end(key)
        return cached[1]
    _memory_cache.pop(key, None)

    session_factory = get_session_factory()
    if session_factory is not None:
        try:
            async with session_factory() as session:
                row = await session.scalar(
                    select(CimaDocumentRow).where(
                        CimaDocumentRow.nregistro == nregistro,
                        CimaDocumentRow.document_type == document_type,
                    )
                )
                if (
                    row
                    and row.source_url == source_url
                    and _now() - DOCUMENT_TTL < row.fetched_at <= _now()
                    and row.content_hash == _document_hash(row.extracted_text)
                ):
                    _remember_document(key, source_url, row.extracted_text, row.fetched_at)
                    return row.extracted_text
        except SQLAlchemyError:
            pass

    text = await _download_and_extract(source_url)
    fetched_at = _now()
    _remember_document(key, source_url, text, fetched_at)
    if session_factory is not None:
        async with session_factory() as session:
            values = {
                "source_url": source_url,
                "content_hash": _document_hash(text),
                "extracted_text": text,
                "fetched_at": fetched_at,
            }
            statement = insert(CimaDocumentRow).values(
                id=str(uuid4()), nregistro=nregistro, document_type=document_type, **values
            )
            statement = statement.on_conflict_do_update(
                constraint="uq_cima_document", set_=values, where=CimaDocumentRow.fetched_at <= fetched_at
            )
            try:
                await session.execute(statement)
                await session.commit()
            except SQLAlchemyError:
                await session.rollback()
                # A cache write failure must not discard a validated official download.
    return text


async def _download_and_extract(url: str) -> str:
    timeout = httpx.Timeout(min(15, get_timeout_seconds()))
    try:
        async with asyncio.timeout(30):
            content, content_type = await retry_official_get(lambda: _download_allowed(url, timeout))
            return await run_in_threadpool(_extract_document_text, content, content_type)
    except httpx.HTTPError as exc:
        raise OfficialDocumentError("No se pudo descargar el documento oficial de AEMPS.") from exc
    except TimeoutError as exc:
        raise OfficialDocumentError("El documento oficial supero el tiempo de consulta.") from exc


def _extract_document_text(content, content_type):
    mime = content_type.split(";", 1)[0].strip().lower()
    if mime == "application/pdf":
        try:
            with open_pdf(content) as document:
                if not 1 <= len(document) <= 80:
                    raise OfficialDocumentError(PDF_PAGE_LIMIT_ERROR)
                return _extract_pdf_text(document)
        except ProtectedPdfError as exc:
            raise OfficialDocumentError(PDF_PAGE_LIMIT_ERROR) from exc
        except OfficialDocumentError:
            raise
        except Exception as exc:
            raise OfficialDocumentError("No se pudo leer el PDF oficial.") from exc
    if mime in {"text/html", "application/xhtml+xml"}:
        parser = _TextParser()
        parser.feed(content.decode("utf-8", errors="replace"))
        if not parser.text.strip() or len(parser.text) > MAX_DOCUMENT_CHARS:
            raise OfficialDocumentError("El documento oficial no tiene texto util o supera el limite.")
        return parser.text
    raise OfficialDocumentError("CIMA/AEMPS devolvio un formato de documento no permitido.")


def _extract_pdf_text(document):
    paragraphs = []
    length = 0
    for page in document:
        with closing(page), closing(page.get_textpage()) as text_page:
            for paragraph in text_paragraphs(text_page):
                length += len(paragraph) + (2 if paragraphs else 0)
                if length > MAX_DOCUMENT_CHARS:
                    raise OfficialDocumentError(PDF_TEXT_LIMIT_ERROR)
                paragraphs.append(paragraph)
    if not paragraphs:
        raise OfficialDocumentError(PDF_TEXT_LIMIT_ERROR)
    return "\n\n".join(paragraphs)


async def _download_allowed(url: str, timeout: httpx.Timeout) -> tuple[bytes, str]:
    current_url = url
    max_bytes = 12 * 1024 * 1024
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        for _redirect in range(4):
            _validate_source_url(current_url)
            async with client.stream(
                "GET",
                current_url,
                headers={"Accept": "application/pdf,text/html"},
            ) as response:
                if response.is_redirect:
                    location = response.headers.get("location")
                    if not location:
                        raise OfficialDocumentError("AEMPS devolvio una redireccion no valida.")
                    current_url = urljoin(str(response.url), location)
                    continue
                response.raise_for_status()
                content_length = response.headers.get("content-length")
                if content_length:
                    try:
                        oversized = int(content_length) > max_bytes
                    except ValueError:
                        oversized = False
                    if oversized:
                        raise OfficialDocumentError("El documento oficial supera el limite de tamano permitido.")
                content = bytearray()
                async for chunk in response.aiter_bytes():
                    content.extend(chunk)
                    if len(content) > max_bytes:
                        raise OfficialDocumentError("El documento oficial supera el limite de tamano permitido.")
                return bytes(content), response.headers.get("content-type", "").lower()
    raise OfficialDocumentError("AEMPS ha devuelto demasiadas redirecciones.")


def _rank_excerpts(text: str, query: str) -> list[str]:
    normalized_query = _normalize_text(query)
    terms = {term for term in re.findall(r"[^\W_]{3,}|\d{3,}", normalized_query)}
    blocks = [re.sub(r"\s+", " ", block).strip() for block in re.split(r"\n\s*\n", text)]
    candidates = []
    for index, block in enumerate(blocks):
        if len(block) < 50:
            continue
        normalized = _normalize_text(block)
        score = sum(normalized.count(term) for term in terms)
        if score and len(block) <= 3000:
            # Never cut off a negation/condition to satisfy the excerpt budget.
            candidates.append((score, -index, block))
    candidates.sort(reverse=True)
    return [item[2] for item in candidates[:5]]


def _normalize_text(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(character for character in decomposed if not unicodedata.combining(character))


def _validate_source_url(url: str) -> None:
    if not is_official_document_url(url):
        raise OfficialDocumentError("El documento no pertenece a un dominio oficial AEMPS permitido.")


class _TextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.ignored = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript"}:
            self.ignored += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript"} and self.ignored:
            self.ignored -= 1
        if not self.ignored and tag in {"p", "div", "li", "section", "h1", "h2", "h3", "h4", "tr"}:
            self.parts.append("\n\n")

    def handle_data(self, data: str) -> None:
        if data.strip() and not self.ignored:
            self.parts.append(data.strip())

    @property
    def text(self) -> str:
        return " ".join(self.parts).strip()
