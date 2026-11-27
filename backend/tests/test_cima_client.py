import math

import httpx
import pytest

from app.services import cima_client


@pytest.fixture(autouse=True)
def clear_catalog_cache():
    cache = getattr(cima_client, "_response_cache", {})
    cache.clear()
    yield
    cache.clear()


def mock_http(monkeypatch, handler):
    original = httpx.AsyncClient
    monkeypatch.setattr(
        cima_client.httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs)
    )


def medicine(registration="123"):
    return {"nregistro": registration, "nombre": "PRUEBA CIMA", "estado": {"aut": 1000}}


def test_only_official_document_links_are_published():
    item = cima_client._map_medicamento(
        {
            **medicine(),
            "docs": [
                {"tipo": 2, "url": "https://untrusted.example/prospecto.pdf"},
                {"tipo": 1, "url": "https://cima.aemps.es:8443/ft.pdf"},
            ],
        }
    )
    assert item.prospecto_url is None
    assert item.ficha_tecnica_url is None


def test_official_state_dates_are_not_discarded():
    assert cima_client._map_medicamento(medicine()).estado == "Autorizado"
    assert cima_client._map_medicamento({**medicine(), "estado": {"aut": 1000, "susp": 2000}}).estado == "Suspendido"
    assert cima_client._map_medicamento({**medicine(), "estado": {"aut": 1000, "rev": 2000}}).estado == "Revocado"
    assert cima_client._map_medicamento({**medicine(), "estado": {}}).estado is None


@pytest.mark.parametrize("payload", [{"unexpected": []}, {"resultados": "broken"}, {"resultados": [None]}])
def test_invalid_catalog_payload_is_not_an_empty_search(payload):
    with pytest.raises(cima_client.CimaClientError):
        cima_client._extract_items(payload)


@pytest.mark.parametrize("value", ["nan", "inf", "-2", "0"])
def test_invalid_timeout_configuration_is_bounded(monkeypatch, value):
    monkeypatch.setenv("CIMA_TIMEOUT_SECONDS", value)
    result = cima_client.get_timeout_seconds()
    assert math.isfinite(result) and result > 0


@pytest.mark.asyncio
async def test_all_pages_and_official_laboratory_filter_are_used(monkeypatch):
    pages = []

    def handle(request):
        assert request.url.params["laboratorio"] == "Laboratorio"
        page = int(request.url.params.get("pagina", 1))
        pages.append(page)
        return httpx.Response(
            200, json={"totalFilas": 2, "pagina": page, "tamanioPagina": 1, "resultados": [medicine(str(page))]}
        )

    mock_http(monkeypatch, handle)
    result = await cima_client.buscar_medicamentos("prueba", laboratorio="Laboratorio")
    assert [item.nregistro for item in result] == ["1", "2"]
    assert pages == [1, 2]


@pytest.mark.asyncio
async def test_transient_get_is_retried_but_not_misreported_as_empty(monkeypatch):
    calls = []

    def handle(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(503)
        return httpx.Response(200, json={"resultados": [medicine()]})

    mock_http(monkeypatch, handle)
    result = await cima_client.buscar_medicamentos("prueba")
    assert result[0].nregistro == "123"
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_catalog_cache_expires_refreshes_and_does_not_share_mutable_models(monkeypatch):
    calls = []
    now = 1000.0
    monkeypatch.setattr(cima_client, "_cache_now", lambda: now)

    def handle(request):
        calls.append(request)
        return httpx.Response(200, json={"resultados": [medicine()]})

    mock_http(monkeypatch, handle)
    first = await cima_client.buscar_medicamentos("prueba")
    first[0].nombre = "mutated caller"
    assert (await cima_client.buscar_medicamentos("prueba"))[0].nombre == "PRUEBA CIMA"
    assert len(calls) == 1
    await cima_client.buscar_medicamentos("prueba", refresh=True)
    assert len(calls) == 2
    now += 61
    await cima_client.buscar_medicamentos("prueba")
    assert len(calls) == 3


@pytest.mark.asyncio
@pytest.mark.parametrize("status,calls", [(404, 1), (400, 1), (503, 2)])
async def test_errors_have_bounded_retries_and_are_not_cached(monkeypatch, status, calls):
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(status)

    mock_http(monkeypatch, handle)
    for _ in range(2):
        with pytest.raises(cima_client.CimaClientError):
            await cima_client.buscar_medicamentos("prueba")
    assert len(requests) == calls * 2
    assert not cima_client._response_cache


@pytest.mark.asyncio
async def test_detail_404_is_not_an_upstream_failure_and_explicit_refresh_bypasses_cache(monkeypatch):
    requests = []

    def handle(request):
        requests.append(request)
        return (
            httpx.Response(404)
            if request.url.params["nregistro"] == "missing"
            else httpx.Response(200, json=medicine())
        )

    mock_http(monkeypatch, handle)
    assert await cima_client.buscar_medicamento_por_nregistro("missing") is None
    assert (await cima_client.buscar_medicamento_por_nregistro("123")).nregistro == "123"
    await cima_client.buscar_medicamento_por_nregistro("123")
    assert len(requests) == 2
    await cima_client.buscar_medicamento_por_nregistro("123", refresh=True)
    assert len(requests) == 3


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", [[], {"error": "unknown"}, medicine("different")])
async def test_detail_shape_and_registration_must_match(monkeypatch, payload):
    mock_http(monkeypatch, lambda request: httpx.Response(200, json=payload))
    with pytest.raises(cima_client.CimaClientError):
        await cima_client.buscar_medicamento_por_nregistro("123")


@pytest.mark.asyncio
async def test_search_never_returns_a_partial_or_repeated_page(monkeypatch):
    mock_http(
        monkeypatch,
        lambda request: httpx.Response(
            200,
            json={
                "totalFilas": 2,
                "pagina": int(request.url.params["pagina"]),
                "tamanioPagina": 1,
                "resultados": [medicine()],
            },
        ),
    )
    with pytest.raises(cima_client.CimaClientError):
        await cima_client.buscar_medicamentos("prueba")
    assert not cima_client._response_cache


@pytest.mark.asyncio
async def test_timeouts_retry_once_and_long_retry_after_is_respected(monkeypatch):
    requests = []

    def timeout(request):
        requests.append(request)
        raise httpx.ReadTimeout("synthetic timeout")

    mock_http(monkeypatch, timeout)
    with pytest.raises(cima_client.CimaClientError):
        await cima_client.buscar_medicamentos("prueba")
    assert len(requests) == 2
    requests.clear()
    # Restore the original constructor before installing another transport.
    monkeypatch.undo()

    def rate_limited(request):
        requests.append(request)
        return httpx.Response(429, headers={"Retry-After": "120"})

    mock_http(monkeypatch, rate_limited)
    with pytest.raises(cima_client.CimaClientError):
        await cima_client.buscar_medicamentos("prueba")
    assert len(requests) == 1


def test_catalog_cache_size_is_bounded():
    for index in range(cima_client.CACHE_SIZE + 1):
        cima_client._remember((index,), [], 60)
    assert len(cima_client._response_cache) == cima_client.CACHE_SIZE
    assert (0,) not in cima_client._response_cache
