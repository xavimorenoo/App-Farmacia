from abc import ABC, abstractmethod
from datetime import datetime

from app.domain.auth.entities import AuthUser


class AuthRepository(ABC):
    @abstractmethod
    def atomic(self): ...

    @abstractmethod
    async def session_active(self, user_id: str, session_id: str) -> bool: ...

    @abstractmethod
    async def rotate_session(self, user_id: str, session_id: str, old_jti: str, new_jti: str) -> bool: ...

    @abstractmethod
    async def revoke_session(self, user_id: str, session_id: str) -> None: ...

    @abstractmethod
    async def delete_user(self, user_id: str) -> None: ...

    @abstractmethod
    async def create_user(self, user: AuthUser) -> AuthUser: ...

    @abstractmethod
    async def get_user_by_email(self, email: str) -> AuthUser | None: ...

    @abstractmethod
    async def get_user(self, user_id: str) -> AuthUser | None: ...

    @abstractmethod
    async def update_password(self, user_id: str, password_hash: str) -> None: ...

    @abstractmethod
    async def save_refresh_session(
        self, user_id: str, jti: str, expires_at: datetime, session_id: str | None = None
    ) -> None: ...

    @abstractmethod
    async def consume_refresh_session(self, user_id: str, jti: str) -> bool: ...

    @abstractmethod
    async def revoke_user_sessions(self, user_id: str) -> None: ...

    @abstractmethod
    async def replace_recovery_codes(self, user_id: str, codes: list[str]) -> None: ...

    @abstractmethod
    async def consume_recovery_code(self, user_id: str, code: str) -> bool: ...

    @abstractmethod
    async def save_password_reset_code(self, user_id: str, code: str, expires_at: datetime) -> None: ...

    @abstractmethod
    async def consume_password_reset_code(self, user_id: str, code: str) -> bool: ...
