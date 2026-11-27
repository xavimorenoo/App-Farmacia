from typing import Any, Protocol

from app.domain.assistant.evidence import Evidence


class LanguageModel(Protocol):
    async def complete(
        self, messages: list[dict[str, Any]], tools: list[dict], *, schema: dict | None = None
    ) -> dict: ...


class ReadOnlyTools(Protocol):
    def definitions(self) -> list[dict]: ...

    async def call(self, name: str, arguments: dict) -> list[Evidence]: ...

    async def check_scope(self) -> None: ...
