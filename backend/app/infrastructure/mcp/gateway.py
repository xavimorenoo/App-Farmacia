import json
from uuid import uuid4

import httpx

from app.core.security import create_access_token
from app.domain.assistant.evidence import AssistantError
from app.infrastructure.llm.ollama import bounded_json, validate_local_url
from app.infrastructure.mcp.evidence import build_evidence
from app.mcp_tools import TOOL_DEFINITIONS, _validate_tool_arguments, execute_tool, ollama_tool_definitions
from app.services.cima_client import get_cima_base_url


class ScopedMcpTools:
    def __init__(self, user, treatments, auth, url, question, registration=None):
        if url:
            validate_local_url(url, mcp=True)
        self.user, self.treatments, self.auth, self.url = user, treatments, auth, url
        self.question = question.casefold()
        self.registrations = {registration} if registration else set()
        self.initialized = False

    def definitions(self):
        return ollama_tool_definitions()

    async def check_scope(self):
        if self.user.session_id and not await self.auth.session_active(self.user.id, self.user.session_id):
            raise AssistantError("La sesion ha finalizado. Vuelve a iniciar sesion.")

    async def _rpc(self, method, params):
        request_id = uuid4().hex
        token = create_access_token(self.user.id, self.user.email, self.user.role, self.user.session_id)
        async with httpx.AsyncClient(timeout=30, trust_env=False, follow_redirects=False) as client:
            data = await bounded_json(
                client,
                self.url,
                {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "method": method,
                    "params": params,
                },
                headers={"Authorization": f"Bearer {token}"},
            )
        if (
            data.get("jsonrpc") != "2.0"
            or data.get("id") != request_id
            or "error" in data
            or not isinstance(data.get("result"), dict)
        ):
            raise ValueError
        return data["result"]

    async def call(self, name, arguments):
        await self.check_scope()
        try:
            _validate_tool_arguments(name, arguments)
            if name in {"search_medicines", "get_medicine", "get_official_document_excerpt"}:
                if get_cima_base_url() != "https://cima.aemps.es/cima/rest":
                    raise ValueError
            # A lookup can originate in this turn or CIMA, not in personal notes.
            if name == "search_medicines":
                query = arguments["nombre"].strip()
                if query.casefold() not in self.question or len(query) > 100 or any(c in query for c in "@\n\r"):
                    raise ValueError
            if name in {"get_medicine", "get_official_document_excerpt"}:
                registration = arguments["nregistro"]
                if registration not in self.registrations and registration.casefold() not in self.question:
                    raise ValueError
            if not self.url:
                result = await execute_tool(name, arguments, self.user, self.treatments)
            else:
                if not self.initialized:
                    info = await self._rpc(
                        "initialize",
                        {
                            "protocolVersion": "2025-06-18",
                            "capabilities": {},
                            "clientInfo": {"name": "app-medica-host", "version": "1.0"},
                        },
                    )
                    if info.get("protocolVersion") != "2025-06-18":
                        raise ValueError
                    listing = await self._rpc("tools/list", {})
                    actual = listing.get("tools")
                    if not isinstance(actual, list) or {t["name"]: t["inputSchema"] for t in actual} != {
                        t["name"]: t["inputSchema"] for t in TOOL_DEFINITIONS
                    }:
                        raise ValueError
                    self.initialized = True
                rpc = await self._rpc("tools/call", {"name": name, "arguments": arguments})
                if rpc.get("isError") is not False or not isinstance(rpc.get("structuredContent"), dict):
                    raise ValueError
                result = rpc["structuredContent"]
            if len(json.dumps(result)) > 262144:
                raise ValueError
            values = build_evidence(name, arguments, result, self.user.timezone)
            if name in {"search_medicines", "get_medicine"}:
                rows = result["data"] if name == "search_medicines" else [result["data"]]
                self.registrations.update(row["nregistro"] for row in rows if row.get("nregistro"))
            return values
        except (httpx.HTTPError, ValueError, TypeError, KeyError):
            raise AssistantError("No se pudo verificar la informacion de la herramienta consultada.") from None
