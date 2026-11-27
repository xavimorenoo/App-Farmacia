from __future__ import annotations

from datetime import date
from typing import Any

from app.application.treatments.service import TreatmentApplicationService
from app.repositories.auth_repository import AuthUser
from app.schemas.treatment import Dose as DoseSchema, Treatment as TreatmentSchema
from app.services.cima_client import buscar_medicamento_por_nregistro, buscar_medicamentos
from app.services.cima_documents import OfficialDocumentError, get_official_excerpt


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "get_upcoming_doses",
        "description": "Consulta las proximas dosis confirmadas del usuario, en orden cronologico.",
        "inputSchema": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 20}},
            "additionalProperties": False,
        },
    },
    {
        "name": "get_daily_schedule",
        "description": "Consulta las dosis del usuario para una fecha local YYYY-MM-DD.",
        "inputSchema": {
            "type": "object",
            "properties": {"date": {"type": "string", "format": "date", "minLength": 10, "maxLength": 10}},
            "required": ["date"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_active_treatments",
        "description": "Lista los tratamientos activos confirmados del usuario.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_treatment",
        "description": "Obtiene un tratamiento del usuario por su identificador.",
        "inputSchema": {
            "type": "object",
            "properties": {"treatment_id": {"type": "string", "minLength": 1, "maxLength": 36}},
            "required": ["treatment_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_medicines",
        "description": "Busca medicamentos en la fuente oficial CIMA/AEMPS.",
        "inputSchema": {
            "type": "object",
            "properties": {"nombre": {"type": "string", "minLength": 2, "maxLength": 200}},
            "required": ["nombre"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_medicine",
        "description": "Obtiene detalle y enlaces oficiales de CIMA por numero de registro.",
        "inputSchema": {
            "type": "object",
            "properties": {"nregistro": {"type": "string", "minLength": 1, "maxLength": 40}},
            "required": ["nregistro"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_official_document_excerpt",
        "description": "Busca fragmentos relevantes en el prospecto o ficha tecnica oficial de AEMPS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nregistro": {"type": "string", "minLength": 1, "maxLength": 40},
                "document_type": {"type": "string", "enum": ["prospecto", "ficha_tecnica"]},
                "query": {"type": "string", "minLength": 3, "maxLength": 500},
            },
            "required": ["nregistro", "document_type", "query"],
            "additionalProperties": False,
        },
    },
]

for tool in TOOL_DEFINITIONS:
    tool["annotations"] = {
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": tool["name"]
        in {
            "search_medicines",
            "get_medicine",
            "get_official_document_excerpt",
        },
    }


class McpToolError(ValueError):
    pass


def ollama_tool_definitions() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool["description"],
                "parameters": tool["inputSchema"],
            },
        }
        for tool in TOOL_DEFINITIONS
    ]


async def execute_tool(
    name: str,
    arguments: dict[str, Any],
    user: AuthUser,
    treatment_service: TreatmentApplicationService,
) -> dict[str, Any]:
    arguments = _validate_tool_arguments(name, arguments)
    if name == "get_upcoming_doses":
        values = await treatment_service.list_upcoming_doses(user.id, arguments.get("limit", 5))
        return {
            "data": [DoseSchema.model_validate(item).model_dump(mode="json") for item in values],
            "sources": [{"label": "Calendario", "type": "calendar", "url": "/calendario"}],
        }
    if name == "get_daily_schedule":
        try:
            target = date.fromisoformat(str(arguments["date"]))
        except (KeyError, ValueError) as exc:
            raise McpToolError("Fecha no valida; usa YYYY-MM-DD.") from exc
        values = await treatment_service.list_doses_by_date(target, user.id, user.timezone)
        return {
            "data": [DoseSchema.model_validate(item).model_dump(mode="json") for item in values],
            "sources": [{"label": "Calendario", "type": "calendar", "url": f"/calendario?date={target}"}],
        }
    if name == "get_active_treatments":
        values = [item for item in await treatment_service.list_treatments(user.id) if item.status.value == "active"]
        return {
            "data": [TreatmentSchema.model_validate(item).model_dump(mode="json") for item in values],
            "sources": [{"label": "Tratamientos", "type": "calendar", "url": "/tratamientos"}],
        }
    if name == "get_treatment":
        treatment = await treatment_service.get_treatment(str(arguments.get("treatment_id", "")), user.id)
        if treatment is None:
            raise McpToolError("Tratamiento no encontrado para el usuario autenticado.")
        return {
            "data": TreatmentSchema.model_validate(treatment).model_dump(mode="json"),
            "sources": [{"label": "Tratamientos", "type": "calendar", "url": "/tratamientos"}],
        }
    if name == "search_medicines":
        medicines = await buscar_medicamentos(str(arguments.get("nombre", "")).strip())
        return {
            "data": [item.model_dump(mode="json") for item in medicines[:10]],
            "sources": [{"label": "CIMA/AEMPS", "type": "cima", "url": "https://cima.aemps.es/cima/publico/home.html"}],
        }
    if name == "get_medicine":
        nregistro = str(arguments.get("nregistro", "")).strip()
        medicine = await buscar_medicamento_por_nregistro(nregistro)
        if medicine is None:
            raise McpToolError("Medicamento no encontrado en CIMA/AEMPS.")
        return {
            "data": medicine.model_dump(mode="json"),
            "sources": [
                {
                    "label": f"CIMA/AEMPS {nregistro}",
                    "type": "cima",
                    "url": f"https://cima.aemps.es/cima/publico/detalle.html?nregistro={nregistro}",
                }
            ],
        }
    if name == "get_official_document_excerpt":
        try:
            data = await get_official_excerpt(
                str(arguments.get("nregistro", "")),
                str(arguments.get("document_type", "")),
                str(arguments.get("query", "")),
            )
        except OfficialDocumentError as exc:
            raise McpToolError(str(exc)) from exc
        return {
            "data": data,
            "sources": [
                {
                    "label": f"{data['document_type']} CIMA/AEMPS",
                    "type": "cima",
                    "url": data["source_url"],
                }
            ],
        }
    raise McpToolError("Herramienta MCP no permitida.")


def _validate_tool_arguments(name: str, arguments: object) -> dict[str, Any]:
    definition = next((tool for tool in TOOL_DEFINITIONS if tool["name"] == name), None)
    if definition is None:
        raise McpToolError("Herramienta MCP no permitida.")
    if not isinstance(arguments, dict):
        raise McpToolError("Los argumentos de la herramienta deben ser un objeto JSON.")

    schema = definition["inputSchema"]
    properties = schema.get("properties", {})
    unexpected = set(arguments) - set(properties)
    if unexpected:
        raise McpToolError("La herramienta contiene argumentos no permitidos.")
    missing = set(schema.get("required", [])) - set(arguments)
    if missing:
        raise McpToolError("Faltan argumentos obligatorios para la herramienta.")

    for key, value in arguments.items():
        field = properties[key]
        if field.get("type") == "string":
            if not isinstance(value, str):
                raise McpToolError(f"El argumento '{key}' debe ser texto.")
            if len(value.strip()) < field.get("minLength", 0):
                raise McpToolError(f"El argumento '{key}' es demasiado corto.")
            if len(value) > field.get("maxLength", len(value)):
                raise McpToolError(f"El argumento '{key}' es demasiado largo.")
            if value not in field.get("enum", [value]):
                raise McpToolError(f"El argumento '{key}' no contiene un valor permitido.")
        elif field.get("type") == "integer":
            if isinstance(value, bool) or not isinstance(value, int):
                raise McpToolError(f"El argumento '{key}' debe ser un entero.")
            if value < field.get("minimum", value) or value > field.get("maximum", value):
                raise McpToolError(f"El argumento '{key}' esta fuera del rango permitido.")
    return arguments
