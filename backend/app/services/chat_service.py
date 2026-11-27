"""Composition boundary for the evidence-only assistant; no clinical rules here."""

import json

from app.application.assistant.service import AssistantService
from app.core.config import get_settings
from app.domain.assistant.evidence import AssistantError as ChatServiceError
from app.infrastructure.llm.ollama import OllamaModel
from app.infrastructure.mcp.gateway import ScopedMcpTools
from app.repositories.registry import get_auth_repository

__all__ = ["ChatServiceError", "stream_chat"]


async def stream_chat(payload, user, treatment_service):
    settings = get_settings()
    context = payload.context.model_dump(exclude_none=True, exclude={"route"}) if payload.context else {}
    question = payload.messages[-1].content
    model = OllamaModel(settings.ollama_base_url, settings.ollama_model)
    tools = ScopedMcpTools(
        user, treatment_service, get_auth_repository(), settings.mcp_internal_url, question, context.get("nregistro")
    )
    async for name, data in AssistantService(model, tools).run(question, context):
        yield f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
