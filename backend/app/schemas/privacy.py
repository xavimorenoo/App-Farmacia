from datetime import datetime
from typing import Literal

from pydantic import BaseModel
from app.schemas.auth import PasswordConfirmation


class AccountDeletion(PasswordConfirmation):
    confirmation: Literal["ELIMINAR"]


class PrivacyPreferences(BaseModel):
    retain_prescription_originals: Literal[False] = False
    retain_chat_history: Literal[False] = False
    updated_at: datetime | None = None


class PrivacyPreferencesPatch(BaseModel):
    retain_prescription_originals: Literal[False] | None = None
    retain_chat_history: Literal[False] | None = None


class DataDeletionRequest(BaseModel):
    id: str
    status: str
    requested_at: datetime
    completed_at: datetime | None = None
