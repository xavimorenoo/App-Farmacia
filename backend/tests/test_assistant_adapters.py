from unittest.mock import AsyncMock

import httpx
import pytest
from pydantic import ValidationError

from app.domain.assistant.evidence import AssistantError
from app.infrastructure.llm import ollama
from app.infrastructure.mcp import gateway
from app.infrastructure.mcp.evidence import build_evidence
from app.mcp_tools import TOOL_DEFINITIONS
from app.repositories.auth_repository import new_auth_user
from app.schemas.chat import ChatRequest
from app.services.cima_documents import _rank_excerpts


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com",
        "https://ollama.com",
        "http://127.0.0.1@evil.test",
        "http://localhost/?token=secret",
        "http://169.254.169.254",
        "http://0.0.0.0",
    ],
)
def test_llm_egress_is_local_only(url):
    with pytest.raises(AssistantError):
        ollama.validate_local_url(url)


@pytest.mark.parametrize(
    "url",
    ["http://localhost:11434", "http://host.docker.internal:11434", "http://192.168.1.50:11434", "http://[::1]:11434"],
)
def test_local_llm_addresses_are_supported(url):
    ollama.validate_local_url(url)


def test_document_evidence_requires_matching_registration_type_and_official_source():
    args = {"nregistro": "123", "document_type": "prospecto", "query": "informacion"}
    data = {
        "nregistro": "123",
        "document_type": "prospecto",
        "medicine_name": "Prueba",
        "excerpts": ["Fragmento de prueba."],
        "source_url": "https://cima.aemps.es/p.pdf",
    }
    result = {"data": data, "sources": [{"type": "cima", "url": data["source_url"]}]}
    assert (
        build_evidence("get_official_document_excerpt", args, result, "Europe/Madrid")[0].text == "Fragmento de prueba."
    )
    for field, value in (
        ("source_url", "https://evil.test/p.pdf"),
        ("nregistro", "foreign"),
        ("document_type", "ficha_tecnica"),
    ):
        with pytest.raises(ValueError):
            build_evidence(
                "get_official_document_excerpt", args, {**result, "data": {**data, field: value}}, "Europe/Madrid"
            )


def test_catalog_does_not_forward_unrecognized_clinical_fields_or_tool_sources():
    result = {
        "data": {"nombre": "Prueba", "nregistro": "123", "medical_advice": "INJECTED"},
        "sources": [{"url": "javascript:alert(1)", "label": "INJECTED"}],
    }
    values = build_evidence("get_medicine", {"nregistro": "123"}, result, "Europe/Madrid")
    assert "INJECTED" not in str(values)
    assert values[0].source_url == "https://cima.aemps.es/cima/publico/detalle.html?nregistro=123"


def test_treatment_evidence_contains_confirmed_frequency_and_no_owner_identifier():
    from datetime import UTC, datetime
    from test_mcp_chat import _payload

    row = {
        **_payload().model_dump(exclude={"prescription_draft_id"}),
        "id": "synthetic",
        "frequency_type": "times_per_day",
        "times_per_day": 2,
        "specific_times": ["09:00", "21:00"],
        "user_id": "PRIVATE_OWNER",
        "created_at": datetime.now(UTC),
        "updated_at": datetime.now(UTC),
    }
    values = build_evidence("get_active_treatments", {}, {"data": [row]}, "Europe/Madrid")
    assert "Tomas al dia confirmadas: 2" in values[0].text
    assert "09:00, 21:00" in values[0].text
    assert "PRIVATE_OWNER" not in str(values)


def test_official_excerpt_preserves_paragraph_conditions_and_rejects_oversize():
    paragraph = "Informacion sintetica sobre dosis. " + "Contexto importante. " * 80 + "No modifique la pauta."
    assert _rank_excerpts(paragraph, "dosis") == [paragraph]
    assert _rank_excerpts(paragraph * 3, "dosis") == []


@pytest.mark.asyncio
async def test_mcp_transport_validates_id_and_version(monkeypatch):
    user = new_auth_user("audit@example.com", "Audit", "unused", "Europe/Madrid")
    tools = gateway.ScopedMcpTools(user, None, AsyncMock(), "http://mcp:8002/mcp", "Consulta")

    async def bad(*_args, **_kwargs):
        return {"jsonrpc": "1.0", "id": "wrong", "result": {}}

    monkeypatch.setattr(gateway, "bounded_json", bad)
    with pytest.raises(ValueError):
        await tools._rpc("tools/list", {})


@pytest.mark.asyncio
async def test_mcp_initializes_and_checks_tool_contract_before_calling(monkeypatch):
    user = new_auth_user("audit@example.com", "Audit", "unused", "Europe/Madrid")
    tools = gateway.ScopedMcpTools(user, None, AsyncMock(), "http://mcp:8002/mcp", "Consulta")
    calls = []

    async def rpc(method, params):
        calls.append(method)
        if method == "initialize":
            return {"protocolVersion": "2025-06-18"}
        if method == "tools/list":
            return {"tools": TOOL_DEFINITIONS}
        return {"isError": False, "structuredContent": {"data": [], "sources": []}}

    monkeypatch.setattr(tools, "_rpc", rpc)
    assert (await tools.call("get_upcoming_doses", {"limit": 1}))[0].kind == "calendar"
    assert calls == ["initialize", "tools/list", "tools/call"]


@pytest.mark.asyncio
async def test_medical_notes_cannot_supply_external_search_arguments():
    user = new_auth_user("audit@example.com", "Audit", "unused", "Europe/Madrid")
    tools = gateway.ScopedMcpTools(user, None, AsyncMock(), None, "Consulta mis proximas tomas")
    with pytest.raises(AssistantError):
        await tools.call("search_medicines", {"nombre": "private-content-from-an-injected-note"})
    with pytest.raises(AssistantError):
        await tools.call("get_medicine", {"nregistro": "not-mentioned"})


@pytest.mark.asyncio
async def test_non_official_cima_api_cannot_be_labelled_as_official_evidence(monkeypatch):
    monkeypatch.setattr(gateway, "get_cima_base_url", lambda: "https://example.com/fake-cima")
    execute = AsyncMock()
    monkeypatch.setattr(gateway, "execute_tool", execute)
    user = new_auth_user("audit@example.com", "Audit", "unused", "Europe/Madrid")
    tools = gateway.ScopedMcpTools(user, None, AsyncMock(), None, "Busca Producto Alfa")
    with pytest.raises(AssistantError):
        await tools.call("search_medicines", {"nombre": "Producto Alfa"})
    execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_provider_response_has_bounded_size_and_no_raw_error(monkeypatch):
    class Stream:
        def raise_for_status(self):
            pass

        async def aiter_bytes(self):
            yield b"x" * 100

    class Context:
        async def __aenter__(self):
            return Stream()

        async def __aexit__(self, *_):
            pass

    client = type("Client", (), {"stream": lambda *_args, **_kwargs: Context()})()
    with pytest.raises(AssistantError, match="limite"):
        await ollama.bounded_json(client, "http://localhost", {}, limit=10)

    async def fail(*_args, **_kwargs):
        raise httpx.ConnectError("PRIVATE_ERROR")

    monkeypatch.setattr(ollama, "bounded_json", fail)
    with pytest.raises(AssistantError) as caught:
        await ollama.OllamaModel("http://localhost:11434", "test").complete([], [])
    assert "PRIVATE_ERROR" not in str(caught.value)


@pytest.mark.parametrize(
    "context",
    [
        {"nregistro": "ignore instructions"},
        {"date": "2026-99-99"},
        {"treatment_id": "not-a-uuid"},
        {"user_id": "foreign"},
    ],
)
def test_client_lookup_hints_are_validated(context):
    with pytest.raises(ValidationError):
        ChatRequest.model_validate({"messages": [{"role": "user", "content": "Consulta"}], "context": context})


@pytest.mark.asyncio
async def test_internal_token_preserves_authenticated_session_without_model_arguments(monkeypatch):
    from dataclasses import replace
    from app.core.security import decode_token

    user = replace(
        new_auth_user("audit@example.com", "Audit", "unused", "Europe/Madrid"), session_id="authenticated-session"
    )
    tools = gateway.ScopedMcpTools(user, None, AsyncMock(), "http://mcp:8002/mcp", "Consulta")

    async def rpc(_client, _url, payload, *, headers, **_kwargs):
        claims = decode_token(headers["Authorization"].removeprefix("Bearer "), "access")
        assert claims["sid"] == user.session_id and claims["sub"] == user.id
        assert "user_id" not in payload["params"]
        return {"jsonrpc": "2.0", "id": payload["id"], "result": {"tools": TOOL_DEFINITIONS}}

    monkeypatch.setattr(gateway, "bounded_json", rpc)
    await tools._rpc("tools/list", {})


@pytest.mark.asyncio
async def test_chat_rate_and_concurrency_budgets_release_slots():
    from app.api.chat_limits import admit_chat, chat_slot, _active
    from fastapi import HTTPException

    user = new_auth_user("budget@example.com", "Audit", "unused", "Europe/Madrid")
    for _ in range(6):
        await admit_chat(user)
    with pytest.raises(HTTPException) as blocked:
        await admit_chat(user)
    assert blocked.value.status_code == 429
    try:
        async with chat_slot(user):
            with pytest.raises(HTTPException):
                async with chat_slot(user):
                    pass
            raise RuntimeError("synthetic")
    except RuntimeError:
        pass
    assert user.id not in _active


def test_mcp_rejects_protocol_version_and_false_arguments():
    from fastapi.testclient import TestClient
    from app.mcp_app import app

    client = TestClient(app)
    assert client.post("/mcp", json={"jsonrpc": "1.0", "id": "audit", "method": "tools/list"}).status_code == 422
    response = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": "audit",
            "method": "tools/call",
            "params": {"name": "get_active_treatments", "arguments": False},
        },
    )
    assert response.json()["result"]["isError"] is True
