from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class UserPublic(BaseModel):
    id: str
    email: EmailStr
    display_name: str
    role: str
    timezone: str
    created_at: datetime


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    email: EmailStr
    display_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=10, max_length=256)
    timezone: str = Field(default="Europe/Madrid", min_length=3, max_length=80)

    @field_validator("display_name")
    @classmethod
    def clean_name(cls, value):
        if len(value.strip()) < 2:
            raise ValueError("Escribe al menos dos caracteres.")
        return value.strip()

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Zona horaria no valida.") from exc
        return value


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserPublic
    recovery_codes: list[str] = Field(default_factory=list)


class RecoveryRequest(BaseModel):
    email: EmailStr
    recovery_code: str
    new_password: str = Field(min_length=10, max_length=256)


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirmRequest(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=12, pattern=r"^[0-9]+$")
    new_password: str = Field(min_length=10, max_length=256)


class RecoveryCodesResponse(BaseModel):
    recovery_codes: list[str]


class PasswordConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=1, max_length=256)


class AdminResetRequest(PasswordConfirmation):
    pass


class MessageResponse(BaseModel):
    message: str
