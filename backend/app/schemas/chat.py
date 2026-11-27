from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from datetime import date
from uuid import UUID


class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=6000)


class ChatContext(BaseModel):
    model_config = ConfigDict(extra="forbid")
    route: str | None = Field(default=None, max_length=100)
    nregistro: str | None = Field(default=None, max_length=40, pattern=r"^[A-Za-z0-9./-]+$")
    treatment_id: str | None = Field(default=None, max_length=36)
    date: str | None = Field(default=None, max_length=10)

    @field_validator("date", "treatment_id")
    @classmethod
    def validate_lookup(cls, value, info):
        if value is not None:
            date.fromisoformat(value) if info.field_name == "date" else UUID(value)
        return value


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    messages: list[ChatMessage] = Field(min_length=1, max_length=12)
    context: ChatContext | None = None

    @model_validator(mode="after")
    def require_user_turn(self) -> "ChatRequest":
        if self.messages[-1].role != "user":
            raise ValueError("El ultimo mensaje debe proceder del usuario.")
        if sum(len(message.content) for message in self.messages) > 24000:
            raise ValueError("La consulta supera el limite de contexto.")
        return self
