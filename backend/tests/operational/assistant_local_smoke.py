"""Explicit operational check: real local Ollama, synthetic in-memory calendar.

Run this file by path; it is not collected by the offline/default test suite.
No external CIMA request, real patient data or model download is required.
"""

import json
from datetime import date, timedelta

import pytest

from app.application.treatments.service import TreatmentApplicationService, TreatmentInput
from app.infrastructure.persistence.memory.treatments import InMemoryTreatmentUnitOfWork, memory_treatment_store
from app.repositories.auth_repository import new_auth_user
from app.schemas.chat import ChatMessage, ChatRequest
from app.services.chat_service import stream_chat


@pytest.mark.asyncio
async def test_local_model_selects_real_calendar_evidence_without_generating_the_answer():
    service = TreatmentApplicationService(lambda: InMemoryTreatmentUnitOfWork(memory_treatment_store))
    user = new_auth_user("smoke@example.com", "Synthetic", "unused", "Europe/Madrid")
    tomorrow = date.today() + timedelta(days=1)
    payload = {
        "medicine_name": "Dato sintetico del calendario CP11",
        "dosage_text": "Dato ficticio confirmado",
        "start_date": tomorrow,
        "end_date": tomorrow,
        "frequency_type": "specific_times",
        "specific_times": ["09:00"],
        "timezone": "Europe/Madrid",
    }
    await service.create_treatment(TreatmentInput(**payload), user.id)
    request = ChatRequest(messages=[ChatMessage(role="user", content="Cual es mi proxima toma?")])
    events = [event async for event in stream_chat(request, user, service)]
    messages = [json.loads(event.split("data: ")[1]) for event in events if event.startswith("event: message")]
    assert messages[0]["mode"] == "evidence", "El modelo no selecciono evidencias; no se imprime la conversacion."
    assert any(item["title"] == payload["medicine_name"] for item in messages[0]["evidence"])
    assert all(item["kind"] == "calendar" for item in messages[0]["evidence"])


@pytest.mark.asyncio
async def test_local_model_selects_an_official_document_not_a_generated_explanation():
    service = TreatmentApplicationService(lambda: InMemoryTreatmentUnitOfWork(memory_treatment_store))
    user = new_auth_user("document-smoke@example.com", "Synthetic", "unused", "Europe/Madrid")
    request = ChatRequest(
        messages=[
            ChatMessage(
                role="user",
                content=(
                    "Consulta el prospecto oficial CIMA del registro 80298 y muestra fragmentos sobre conservacion."
                ),
            )
        ]
    )
    events = [event async for event in stream_chat(request, user, service)]
    answer = next(json.loads(event.split("data: ")[1]) for event in events if event.startswith("event: message"))
    assert answer["mode"] == "evidence", "No hubo evidencia; no se imprime la conversacion."
    assert any(
        item["kind"] == "document" and item["source_url"].startswith("https://cima.aemps.es/")
        for item in answer["evidence"]
    )
