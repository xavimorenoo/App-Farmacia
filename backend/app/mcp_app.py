from __future__ import annotations

import json
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.api.dependencies import current_user
from app.api.privacy_safety import install_privacy_safety
from app.application.treatments.service import TreatmentApplicationService
from app.repositories.auth_repository import AuthUser
from app.repositories.registry import get_treatment_service
from app.mcp_tools import TOOL_DEFINITIONS, McpToolError, execute_tool
from app.api.operations import RequestOperations, router as operations_router
from app.core.config import get_settings
from app.core.observability import configure_logging
from app.core.security import validate_security_configuration
from app.services.cima_client import get_frontend_origins
from app.db.session import dispose_engine


@asynccontextmanager
async def lifespan(_app):
    settings = get_settings()
    validate_security_configuration(settings, get_frontend_origins())
    if not settings.is_test:
        configure_logging()
    try:
        yield
    finally:
        await dispose_engine()


app = FastAPI(title="App Medica Internal MCP", docs_url=None, redoc_url=None, lifespan=lifespan)
install_privacy_safety(app)
app.add_middleware(RequestOperations)
app.include_router(operations_router, prefix="/health")


class JsonRpcRequest(BaseModel):
    jsonrpc: Literal["2.0"] = "2.0"
    id: str | int | None = None
    method: str
    params: dict[str, Any] = Field(default_factory=dict)


@app.post("/mcp")
async def mcp_endpoint(
    payload: JsonRpcRequest,
    user: AuthUser = Depends(current_user),
    treatment_service: TreatmentApplicationService = Depends(get_treatment_service),
) -> dict[str, Any]:
    if payload.method == "initialize":
        result = {
            "protocolVersion": "2025-06-18",
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "app-medica", "version": "1.0.0"},
        }
    elif payload.method == "tools/list":
        result = {"tools": TOOL_DEFINITIONS}
    elif payload.method == "tools/call":
        try:
            tool_result = await execute_tool(
                str(payload.params.get("name", "")),
                payload.params.get("arguments", {}),
                user,
                treatment_service,
            )
        except McpToolError as exc:
            result = {"isError": True, "content": [{"type": "text", "text": str(exc)}]}
        else:
            result = {
                "isError": False,
                "structuredContent": tool_result,
                "content": [{"type": "text", "text": json.dumps(tool_result, ensure_ascii=False)}],
            }
    else:
        raise HTTPException(status_code=404, detail="Metodo MCP no soportado.")
    return {"jsonrpc": "2.0", "id": payload.id, "result": result}
