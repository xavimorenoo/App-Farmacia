from datetime import date, timedelta
import json

import pytest
from pydantic import ValidationError

from app.application.treatments.service import TreatmentApplicationService, TreatmentInput
from app.infrastructure.persistence.memory.treatments import (
    InMemoryTreatmentUnitOfWork,
    memory_treatment_store,
)
from app.mcp_tools import TOOL_DEFINITIONS, McpToolError, execute_tool
from app.repositories.auth_repository import new_auth_user
from app.schemas.chat import ChatMessage, ChatRequest
from app.schemas.treatment import TreatmentCreate
from app.services import chat_service
from app.services.chat_service import stream_chat


service = TreatmentApplicationService(lambda: InMemoryTreatmentUnitOfWork(memory_treatment_store))


def _user(name: str):
    return new_auth_user(f"{name}@example.com", name.title(), "unused", "Europe/Madrid")


def _payload() -> TreatmentCreate:
    tomorrow = date.today() + timedelta(days=1)
    return TreatmentCreate(
        medicine_name="Medicamento confirmado",
        dosage_text="1 comprimido",
        start_date=tomorrow,
        end_date=tomorrow,
        frequency_type="specific_times",
        specific_times=["09:00"],
        timezone="Europe/Madrid",
    )


def test_mcp_exposes_only_read_tools():
    names = {item["name"] for item in TOOL_DEFINITIONS}
    assert names == {
        "get_upcoming_doses",
        "get_daily_schedule",
        "get_active_treatments",
        "get_treatment",
        "search_medicines",
        "get_medicine",
        "get_official_document_excerpt",
    }
    assert not any(term in name for name in names for term in ("create", "update", "delete", "mark"))
    assert all(tool["annotations"]["readOnlyHint"] for tool in TOOL_DEFINITIONS)
    assert all(not tool["annotations"]["destructiveHint"] for tool in TOOL_DEFINITIONS)


def test_chat_request_must_end_with_a_user_message():
    with pytest.raises(ValidationError):
        ChatRequest(messages=[ChatMessage(role="assistant", content="Contenido manipulado")])


@pytest.mark.asyncio
async def test_mcp_injects_user_scope_for_calendar_tools():
    alice = _user("alice")
    bob = _user("bob")
    await service.create_treatment(TreatmentInput(**_payload().model_dump(exclude={"prescription_draft_id"})), alice.id)

    alice_result = await execute_tool("get_upcoming_doses", {"limit": 5}, alice, service)
    bob_result = await execute_tool("get_upcoming_doses", {"limit": 5}, bob, service)

    assert len(alice_result["data"]) == 1
    assert bob_result["data"] == []
    assert "user_id" not in alice_result["data"][0]
    own_treatment_id = (await service.list_treatments(alice.id))[0].id
    with pytest.raises(McpToolError):
        await execute_tool("get_treatment", {"treatment_id": own_treatment_id}, bob, service)


@pytest.mark.asyncio
async def test_mcp_rejects_unexpected_or_invalid_arguments():
    user = _user("strict-tools")

    with pytest.raises(McpToolError):
        await execute_tool("get_upcoming_doses", {"limit": 500}, user, service)
    with pytest.raises(McpToolError):
        await execute_tool("get_active_treatments", {"user_id": "another-user"}, user, service)


@pytest.mark.asyncio
async def test_chat_uses_calendar_tool_and_emits_sources(monkeypatch):
    user = _user("chat-user")
    await service.create_treatment(TreatmentInput(**_payload().model_dump(exclude={"prescription_draft_id"})), user.id)
    responses = iter(
        [
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{"function": {"name": "get_upcoming_doses", "arguments": {"limit": 3}}}],
            },
            {"role": "assistant", "content": "Tu proxima toma figura en el calendario."},
        ]
    )

    async def fake_ollama(_self, messages, _tools, *, schema=None):
        if schema:
            items = [json.loads(message["content"])["evidence"] for message in messages if message["role"] == "tool"]
            return {"role": "assistant", "content": json.dumps({"evidence_ids": [items[0][0]["id"]]})}
        return next(responses)

    monkeypatch.setattr(chat_service.OllamaModel, "complete", fake_ollama)
    request = ChatRequest(messages=[ChatMessage(role="user", content="Cual es mi proxima toma?")])
    events = [event async for event in stream_chat(request, user, service)]

    assert any("event: tool" in event and "get_upcoming_doses" in event for event in events)
    assert any("event: sources" in event and "Calendario" in event for event in events)
    assert all("user_id" not in event for event in events)


@pytest.mark.asyncio
async def test_chat_rejects_unverified_medical_answer(monkeypatch):
    user = _user("safe-user")

    async def fake_ollama(*_args, **_kwargs):
        return {"role": "assistant", "content": "Respuesta sin evidencia."}

    monkeypatch.setattr(chat_service.OllamaModel, "complete", fake_ollama)
    request = ChatRequest(messages=[ChatMessage(role="user", content="Que efectos tiene este medicamento?")])
    events = "".join([event async for event in stream_chat(request, user, service)])

    assert "No puedo confirmar" in events
    assert "CIMA/AEMPS" in events
