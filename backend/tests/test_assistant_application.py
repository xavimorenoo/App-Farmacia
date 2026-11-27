import asyncio
import json
from unittest.mock import AsyncMock

import pytest

from app.application.assistant import service as module
from app.application.assistant.service import AssistantService, SELECTION_SCHEMA
from app.domain.assistant.evidence import AssistantError, Evidence
from app.mcp_tools import ollama_tool_definitions


def evidence(identifier="host-only", kind="document"):
    return Evidence(
        identifier,
        kind,
        "Documento sintetico",
        "Fragmento sintetico completo. No es consejo medico.",
        "https://cima.aemps.es/cima/p.pdf",
        "CIMA/AEMPS",
        "2026-10-20T08:00:00Z",
    )


class Tools:
    def __init__(self, values=None):
        self.call = AsyncMock(return_value=values if values is not None else [evidence()])
        self.check_scope = AsyncMock()

    def definitions(self):
        return ollama_tool_definitions()


class Model:
    def __init__(self, selection=None):
        self.calls = []
        self.selection = selection if selection is not None else {"evidence_ids": ["host-only"]}

    async def complete(self, messages, tools, *, schema=None):
        self.calls.append((messages.copy(), tools, schema))
        if schema:
            assert schema == SELECTION_SCHEMA and not tools
            return {"role": "assistant", "content": json.dumps(self.selection)}
        if len(self.calls) == 1:
            return {
                "role": "assistant",
                "content": "UNTRUSTED_MODEL_TEXT",
                "tool_calls": [
                    {"function": {"name": "get_upcoming_doses", "arguments": {"limit": 1}}},
                ],
            }
        return {"role": "assistant", "content": "UNTRUSTED_FINAL_TEXT"}


async def turn(model, tools, question="Consulta el calendario", context=None):
    return [event async for event in AssistantService(model, tools).run(question, context or {})]


@pytest.mark.asyncio
async def test_only_host_evidence_is_returned_and_tool_progress_precedes_completion():
    model, tools = Model(), Tools()
    iterator = AssistantService(model, tools).run("Consulta el calendario", {})
    assert await anext(iterator) == ("tool", {"name": "get_upcoming_doses", "status": "running"})
    tools.call.assert_not_awaited()
    events = [event async for event in iterator]
    answer = next(data for name, data in events if name == "message")
    assert answer["evidence"] == [evidence().to_dict()]
    assert "UNTRUSTED" not in json.dumps(events)
    assert tools.check_scope.await_count >= 2


@pytest.mark.parametrize(
    "selection",
    [
        {"evidence_ids": ["unknown"]},
        {"evidence_ids": ["host-only"], "answer": "invented"},
        {"evidence_ids": ["host-only", "host-only"]},
        {"evidence_ids": "host-only"},
        {"evidence_ids": [None]},
        {},
        [],
    ],
)
@pytest.mark.asyncio
async def test_invalid_selection_fails_closed(selection):
    events = await turn(Model(selection), Tools())
    answer = next(data for name, data in events if name == "message")
    assert answer["evidence"] == [] and answer["mode"] == "refusal"
    assert next(data for name, data in events if name == "sources") == {"items": []}


@pytest.mark.asyncio
async def test_id_from_another_turn_cannot_be_selected():
    events = await turn(Model({"evidence_ids": ["previous-turn"]}), Tools([evidence("new-turn")]))
    assert next(data for name, data in events if name == "message")["evidence"] == []


@pytest.mark.parametrize(
    "question",
    ["Puedo cambiar mi dosis?", "Debo tomar dos pastillas?", "Puedo omitir mi toma?", "Que enfermedad tengo?"],
)
@pytest.mark.asyncio
async def test_clinical_decisions_are_refused_without_consulting_model(question):
    model, tools = Model(), Tools()
    events = await turn(model, tools, question)
    assert not model.calls
    tools.call.assert_not_awaited()
    assert next(data for name, data in events if name == "message")["mode"] == "refusal"


@pytest.mark.asyncio
async def test_revoked_scope_cannot_release_evidence():
    tools = Tools()
    tools.check_scope.side_effect = [None, AssistantError("La sesion ha finalizado.")]
    observed = []
    with pytest.raises(AssistantError):
        async for event in AssistantService(Model(), tools).run("Consulta", {}):
            observed.append(event)
    assert all(name not in {"message", "sources"} for name, _ in observed)


@pytest.mark.asyncio
async def test_timeout_and_cancellation_propagate_without_partial_answer(monkeypatch):
    class Slow:
        async def complete(self, *_args, **_kwargs):
            await asyncio.sleep(1)

    monkeypatch.setattr(module, "TURN_SECONDS", 0.01)
    with pytest.raises(AssistantError, match="tiempo limite"):
        await turn(Slow(), Tools())
    monkeypatch.setattr(module, "TURN_SECONDS", 5)
    task = asyncio.create_task(turn(Slow(), Tools()))
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


@pytest.mark.asyncio
async def test_tool_errors_are_not_forwarded_to_model():
    tools, model = Tools(), Model()
    tools.call.side_effect = AssistantError("PRIVATE_PAYLOAD_MUST_NOT_APPEAR")
    await turn(model, tools)
    assert "PRIVATE_PAYLOAD" not in json.dumps(model.calls)


@pytest.mark.asyncio
async def test_injected_prose_cannot_be_added_to_selected_document():
    class Injected(Model):
        async def complete(self, messages, tools, *, schema=None):
            if schema:
                return {"content": json.dumps({"evidence_ids": ["host-only"], "text": "INJECTED"})}
            return await super().complete(messages, tools, schema=schema)

    events = await turn(Injected(), Tools())
    assert "INJECTED" not in json.dumps(events)
