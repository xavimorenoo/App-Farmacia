from datetime import datetime

import base64

from cryptography.hazmat.primitives.asymmetric import ec
from pydantic import BaseModel, Field, HttpUrl, field_validator

from app.domain.notifications.endpoints import validate_push_endpoint


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=86, max_length=88)
    auth: str = Field(min_length=22, max_length=24)

    @field_validator("p256dh", "auth")
    @classmethod
    def validate_key(cls, value, info):
        try:
            decoded = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
            if info.field_name == "p256dh":
                ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), decoded)
            elif len(decoded) != 16:
                raise ValueError
        except (ValueError, TypeError) as exc:
            raise ValueError("Clave de suscripcion push no valida.") from exc
        return value


class PushSubscriptionCreate(BaseModel):
    endpoint: HttpUrl
    keys: PushKeys

    @field_validator("endpoint")
    @classmethod
    def validate_endpoint(cls, value):
        validate_push_endpoint(str(value))
        return value


class PushSubscriptionDelete(BaseModel):
    endpoint: HttpUrl


class PushSubscriptionStatus(BaseModel):
    registered: bool


class PushSubscriptionPublic(BaseModel):
    id: str
    created_at: datetime
    user_agent: str | None = None


class VapidKeyResponse(BaseModel):
    public_key: str | None
    available: bool


class NotificationClaimResponse(BaseModel):
    claim_token: str


class NotificationAck(BaseModel):
    claim_token: str | None = Field(default=None, min_length=1, max_length=36)
