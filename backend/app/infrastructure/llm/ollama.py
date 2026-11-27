import ipaddress
import json
from urllib.parse import urlsplit

import httpx

from app.domain.assistant.evidence import AssistantError


def validate_local_url(url: str, *, mcp: bool = False) -> None:
    try:
        parts = urlsplit(url)
        host = parts.hostname
        allowed = host in {"localhost", "host.docker.internal", "mcp" if mcp else "localhost"}
        if not allowed:
            address = ipaddress.ip_address(host or "")
            allowed = address.is_loopback or any(
                address in ipaddress.ip_network(network)
                for network in (
                    "10.0.0.0/8",
                    "172.16.0.0/12",
                    "192.168.0.0/16",
                    "100.64.0.0/10",
                    "fc00::/7",
                )
                if address.version == ipaddress.ip_network(network).version
            )
        if (
            not allowed
            or parts.scheme not in {"http", "https"}
            or parts.username
            or parts.password
            or parts.query
            or parts.fragment
            or any(c.isspace() for c in url)
        ):
            raise ValueError
        _ = parts.port
    except (ValueError, TypeError):
        raise AssistantError("El asistente requiere una direccion de servidor local valida.") from None


async def bounded_json(client, url, payload, *, headers=None, limit=262144):
    async with client.stream("POST", url, json=payload, headers=headers) as response:
        response.raise_for_status()
        body = bytearray()
        async for part in response.aiter_bytes():
            body.extend(part)
            if len(body) > limit:
                raise AssistantError("La respuesta del servidor supera el limite permitido.")
    data = json.loads(body)
    if not isinstance(data, dict):
        raise ValueError
    return data


class OllamaModel:
    def __init__(self, base_url: str, model: str):
        validate_local_url(base_url)
        self.url, self.model = f"{base_url}/api/chat", model

    async def complete(self, messages, tools, *, schema=None):
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "think": False,
            "options": {"temperature": 0, "num_ctx": 16384, "num_predict": 1024},
        }
        if tools:
            payload["tools"] = tools
        if schema:
            payload["format"] = schema
        try:
            async with httpx.AsyncClient(timeout=90, trust_env=False, follow_redirects=False) as client:
                data = await bounded_json(client, self.url, payload, limit=65536)
            message = data.get("message")
            if not isinstance(message, dict) or message.get("role") != "assistant":
                raise ValueError
            return message
        except (httpx.HTTPError, ValueError, TypeError):
            raise AssistantError(
                "Ollama no esta disponible o devolvio una respuesta no valida. Revisa el modelo local."
            ) from None
