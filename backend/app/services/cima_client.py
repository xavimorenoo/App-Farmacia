import asyncio
import math
import os
import time
from collections import OrderedDict
from copy import deepcopy
from urllib.parse import urljoin

import httpx

from app.schemas.medicamento import Medicamento, Presentacion
from app.services.cima_http import retry_official_get
from app.services.cima_urls import is_official_document_url


DEFAULT_CIMA_BASE_URL = "https://cima.aemps.es/cima/rest"
DEFAULT_FRONTEND_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"
DEFAULT_TIMEOUT_SECONDS = 10.0
MAX_RESULTS = 1000
CACHE_SIZE = 128
_response_cache: OrderedDict[tuple, tuple[float, object]] = OrderedDict()


def _cache_now():
    return time.monotonic()


class CimaClientError(RuntimeError):
    """Raised when CIMA cannot be queried or returns an unexpected response."""


class CimaQueryError(CimaClientError):
    pass


def _cached(key):
    value = _response_cache.get(key)
    if value and value[0] > _cache_now():
        _response_cache.move_to_end(key)
        return deepcopy(value[1])
    _response_cache.pop(key, None)
    return None


def _remember(key, value, ttl):
    _response_cache[key] = (_cache_now() + ttl, deepcopy(value))
    _response_cache.move_to_end(key)
    while len(_response_cache) > CACHE_SIZE:
        _response_cache.popitem(last=False)


async def _json(client, url, params, *, not_found=False):
    async def request():
        response = await client.get(url, params=params, headers={"Accept": "application/json"})
        response.raise_for_status()
        return response

    try:
        response = await retry_official_get(request)
        return response.json()
    except httpx.HTTPStatusError as exc:
        if not_found and exc.response.status_code == 404:
            return None
        raise CimaClientError("CIMA/AEMPS no esta disponible. Intentalo de nuevo mas tarde.") from exc
    except httpx.HTTPError as exc:
        raise CimaClientError("No se ha podido conectar con CIMA/AEMPS.") from exc
    except ValueError as exc:
        raise CimaClientError("CIMA/AEMPS ha devuelto una respuesta no JSON.") from exc


def get_cima_base_url() -> str:
    return os.getenv("CIMA_BASE_URL", DEFAULT_CIMA_BASE_URL).rstrip("/")


def get_frontend_origins() -> list[str]:
    raw_origins = os.getenv("FRONTEND_ORIGIN", DEFAULT_FRONTEND_ORIGINS)
    return [origin.strip() for origin in raw_origins.split(",") if origin.strip()]


def get_timeout_seconds() -> float:
    raw_value = os.getenv("CIMA_TIMEOUT_SECONDS")
    if not raw_value:
        return DEFAULT_TIMEOUT_SECONDS

    try:
        value = float(raw_value)
        return min(value, 30.0) if math.isfinite(value) and value > 0 else DEFAULT_TIMEOUT_SECONDS
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS


async def buscar_medicamentos(
    nombre: str,
    comercializado: bool | None = None,
    receta: bool | None = None,
    laboratorio: str | None = None,
    *,
    refresh: bool = False,
) -> list[Medicamento]:
    url = f"{get_cima_base_url()}/medicamentos"
    params: dict[str, str] = {"nombre": nombre}
    if comercializado is not None:
        params["comerc"] = _to_cima_bool(comercializado)
    if receta is not None:
        params["receta"] = _to_cima_bool(receta)
    if laboratorio and laboratorio.strip():
        params["laboratorio"] = laboratorio.strip()
    key = (url, tuple(sorted(params.items())))
    cached = None if refresh else _cached(key)
    if cached is not None:
        return cached
    items = []
    try:
        async with (
            asyncio.timeout(30),
            httpx.AsyncClient(timeout=httpx.Timeout(get_timeout_seconds()), follow_redirects=False) as client,
        ):
            expected_total = None
            seen = set()
            for page in range(1, MAX_RESULTS + 1):
                payload = await _json(client, url, {**params, "pagina": str(page)})
                raw_items = _extract_items(payload)
                total = _page_total(payload, page)
                if total is not None and total > MAX_RESULTS:
                    raise CimaQueryError("Hay demasiados resultados. Concreta el nombre o el laboratorio.")
                if page > 1 and total != expected_total:
                    raise CimaClientError(
                        "Los resultados de CIMA han cambiado durante la consulta. Repite la busqueda."
                    )
                expected_total = total
                for raw in raw_items:
                    item = _map_medicamento(raw)
                    if not item.nregistro or not item.nombre or item.nregistro in seen:
                        raise CimaClientError("CIMA/AEMPS ha devuelto resultados incompletos o repetidos.")
                    seen.add(item.nregistro)
                    items.append(item)
                if len(items) > MAX_RESULTS:
                    raise CimaQueryError("Hay demasiados resultados. Concreta la busqueda.")
                if total is None or len(items) == total:
                    break
                if not raw_items or len(items) > total:
                    raise CimaClientError("CIMA/AEMPS ha devuelto una pagina incompleta.")
            else:
                raise CimaClientError("No se pudo completar la paginacion de CIMA/AEMPS.")
    except TimeoutError as exc:
        raise CimaClientError("CIMA/AEMPS ha superado el tiempo de consulta. Intentalo de nuevo.") from exc
    _remember(key, items, 60)
    return items


async def buscar_medicamento_por_nregistro(nregistro: str, *, refresh: bool = False) -> Medicamento | None:
    url = f"{get_cima_base_url()}/medicamento"
    key = (url, nregistro)
    cached = None if refresh else _cached(key)
    if cached is not None:
        return cached
    try:
        async with (
            asyncio.timeout(30),
            httpx.AsyncClient(timeout=httpx.Timeout(get_timeout_seconds()), follow_redirects=False) as client,
        ):
            payload = await _json(client, url, {"nregistro": nregistro}, not_found=True)
    except TimeoutError as exc:
        raise CimaClientError("CIMA/AEMPS ha superado el tiempo de consulta.") from exc
    if payload is None or payload == {}:
        return None
    if not isinstance(payload, dict) or str(payload.get("nregistro", "")) != nregistro or not payload.get("nombre"):
        raise CimaClientError("CIMA/AEMPS ha devuelto un detalle no valido para este registro.")
    item = _map_medicamento(payload)
    _remember(key, item, 300)
    return item


def _extract_items(payload: object) -> list[dict]:
    if isinstance(payload, list):
        resultados = payload

    if isinstance(payload, dict):
        resultados = payload.get("resultados")
    if (
        isinstance(payload, (dict, list))
        and isinstance(resultados, list)
        and all(isinstance(item, dict) for item in resultados)
    ):
        return resultados
    raise CimaClientError("CIMA/AEMPS ha devuelto una respuesta con formato no valido.")


def _page_total(payload, page):
    if not isinstance(payload, dict) or not any(key in payload for key in ("totalFilas", "pagina", "tamanioPagina")):
        return None
    total, current, size = (payload.get(key) for key in ("totalFilas", "pagina", "tamanioPagina"))
    if any(type(value) is not int for value in (total, current, size)) or total < 0 or current != page or size < 1:
        raise CimaClientError("CIMA/AEMPS ha devuelto una paginacion no valida.")
    return total


def _map_medicamento(item: dict) -> Medicamento:
    prospecto_url = None
    ficha_tecnica_url = None

    for doc in item.get("docs") if isinstance(item.get("docs"), list) else []:
        if not isinstance(doc, dict):
            continue

        doc_url = _document_url(doc)
        if not doc_url:
            continue

        doc_type = doc.get("tipo")
        if doc_type in (1, "1"):
            ficha_tecnica_url = doc_url
        elif doc_type in (2, "2"):
            prospecto_url = doc_url

    return Medicamento(
        nregistro=_optional_text(item.get("nregistro")),
        nombre=_optional_text(item.get("nombre")),
        principios_activos=_optional_text(item.get("pactivos")),
        laboratorio=_optional_text(item.get("labtitular")),
        estado=_estado_text(item.get("estado")),
        comercializado=item.get("comerc") if isinstance(item.get("comerc"), bool) else None,
        requiere_receta=item.get("receta") if isinstance(item.get("receta"), bool) else None,
        afecta_conduccion=item.get("conduc") if isinstance(item.get("conduc"), bool) else None,
        triangulo_negro=item.get("triangulo") if isinstance(item.get("triangulo"), bool) else None,
        prospecto_url=prospecto_url,
        ficha_tecnica_url=ficha_tecnica_url,
        presentaciones=_map_presentaciones(item.get("presentaciones")),
    )


def _map_presentaciones(value: object) -> list[Presentacion]:
    if not isinstance(value, list):
        return []

    presentaciones = []
    for item in value:
        if not isinstance(item, dict):
            continue

        presentaciones.append(
            Presentacion(
                cn=_optional_text(item.get("cn")),
                nombre=_optional_text(item.get("nombre")),
                estado=_estado_text(item.get("estado")),
                comercializado=item.get("comerc") if isinstance(item.get("comerc"), bool) else None,
            )
        )

    return presentaciones


def _document_url(doc: dict) -> str | None:
    for url in (doc.get("url"), doc.get("urlHtml")):
        if isinstance(url, str) and url.strip():
            candidate = urljoin("https://cima.aemps.es/cima/", url.strip())
            if is_official_document_url(candidate):
                return candidate
    return None


def _estado_text(value: object) -> str | None:
    if isinstance(value, str):
        return _optional_text(value)

    if isinstance(value, dict):
        label = _optional_text(value.get("nombre") or value.get("codigo"))
        if label:
            return label
        for field, state in (("rev", "Revocado"), ("susp", "Suspendido"), ("aut", "Autorizado")):
            raw_date = value.get(field)
            if type(raw_date) in (int, float) and math.isfinite(raw_date):
                return state

    return None


def _optional_text(value: object) -> str | None:
    if value is None or isinstance(value, (dict, list, bool)):
        return None

    text = str(value).strip()
    return text or None


def _to_cima_bool(value: bool) -> str:
    return "1" if value else "0"
