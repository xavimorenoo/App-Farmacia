from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4


@dataclass(frozen=True)
class AuthUser:
    id: str
    email: str
    display_name: str
    password_hash: str
    role: str
    timezone: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    session_id: str | None = None


def new_auth_user(
    email: str,
    display_name: str,
    password_hash: str,
    timezone: str,
    role: str = "user",
) -> AuthUser:
    now = datetime.now(UTC)
    return AuthUser(
        id=str(uuid4()),
        email=email.casefold(),
        display_name=display_name.strip(),
        password_hash=password_hash,
        role=role,
        timezone=timezone,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
