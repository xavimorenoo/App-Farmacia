import asyncio
from contextlib import asynccontextmanager
from copy import copy, deepcopy
from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

from app.application.auth.ports import AuthRepository
from app.core.security import hash_password_reset_code, hash_secret
from app.domain.auth.entities import AuthUser


class InMemoryAuthRepository(AuthRepository):
    def __init__(self) -> None:
        self.users: dict[str, AuthUser] = {}
        self.emails: dict[str, str] = {}
        self.sessions: dict[str, tuple[str, datetime, bool]] = {}
        self.recovery_codes: dict[str, set[str]] = {}
        self.password_reset_codes: dict[str, tuple[str, datetime, bool]] = {}
        self.session_ids: dict[str, str] = {}
        self._lock = asyncio.Lock()

    @asynccontextmanager
    async def atomic(self):
        async with self._lock:
            bound = copy(self)
            bound._after_commit = []
            names = ("users", "emails", "sessions", "session_ids", "recovery_codes", "password_reset_codes")
            for name in names:
                setattr(bound, name, deepcopy(getattr(self, name)))
            yield bound
            for name in names:
                setattr(self, name, getattr(bound, name))
            for action in bound._after_commit:
                action()

    async def session_active(self, user_id: str, session_id: str) -> bool:
        key = self.session_ids.get(session_id)
        value = self.sessions.get(key)
        return bool(value and value[0] == user_id and not value[2] and value[1] > datetime.now(UTC))

    async def rotate_session(self, user_id, session_id, old_jti, new_jti):
        if self.session_ids.get(session_id) != hash_secret(old_jti) or not await self.session_active(
            user_id, session_id
        ):
            return False
        value = self.sessions.pop(hash_secret(old_jti))
        self.sessions[hash_secret(new_jti)] = value
        self.session_ids[session_id] = hash_secret(new_jti)
        return True

    async def revoke_session(self, user_id, session_id):
        key = self.session_ids.get(session_id)
        value = self.sessions.get(key)
        if value and value[0] == user_id:
            self.sessions[key] = (value[0], value[1], True)
        self._defer(lambda: self._remove_push(user_id, session_id))

    def _defer(self, action):
        if hasattr(self, "_after_commit"):
            self._after_commit.append(action)
        else:
            action()

    @staticmethod
    def _remove_push(user_id, session_id=None):
        from app.repositories.registry import memory_push_repository

        for key, value in list(memory_push_repository.records.items()):
            if value.user_id == user_id and (session_id is None or value.session_id in (None, session_id)):
                del memory_push_repository.records[key]

    async def delete_user(self, user_id):
        from app.repositories.registry import memory_privacy_repository
        from app.infrastructure.persistence.memory.treatments import memory_treatment_store
        from app.services.receta_repository import memory_prescription_repository

        user = self.users.pop(user_id, None)
        if user:
            self.emails.pop(user.email, None)
        await self.revoke_user_sessions(user_id)
        self.recovery_codes.pop(user_id, None)
        self.password_reset_codes.pop(user_id, None)
        for key, value in list(self.sessions.items()):
            if value[0] == user_id:
                del self.sessions[key]
                self.session_ids = {sid: hashed for sid, hashed in self.session_ids.items() if hashed != key}

        def cleanup():
            memory_privacy_repository.preferences.pop(user_id, None)
            memory_privacy_repository.requests.pop(user_id, None)
            memory_treatment_store.delete_user(user_id)
            memory_prescription_repository.delete_user(user_id)

        self._defer(cleanup)

    async def create_user(self, user: AuthUser) -> AuthUser:
        if user.email in self.emails:
            raise ValueError("Ya existe una cuenta con ese correo.")
        self.users[user.id] = user
        self.emails[user.email] = user.id
        return user

    async def get_user_by_email(self, email: str) -> AuthUser | None:
        user_id = self.emails.get(email.casefold())
        return self.users.get(user_id) if user_id else None

    async def get_user(self, user_id: str) -> AuthUser | None:
        return self.users.get(user_id)

    async def update_password(self, user_id: str, password_hash: str) -> None:
        user = self.users[user_id]
        self.users[user_id] = replace(user, password_hash=password_hash, updated_at=datetime.now(UTC))
        self.password_reset_codes.pop(user_id, None)

    async def save_refresh_session(
        self, user_id: str, jti: str, expires_at: datetime, session_id: str | None = None
    ) -> None:
        self.sessions[hash_secret(jti)] = (user_id, expires_at, False)
        self.session_ids[session_id or str(uuid4())] = hash_secret(jti)

    async def consume_refresh_session(self, user_id: str, jti: str) -> bool:
        key = hash_secret(jti)
        session = self.sessions.get(key)
        if not session or session[0] != user_id or session[2] or session[1] <= datetime.now(UTC):
            return False
        self.sessions[key] = (session[0], session[1], True)
        return True

    async def revoke_user_sessions(self, user_id: str) -> None:
        for key, session in list(self.sessions.items()):
            if session[0] == user_id:
                self.sessions[key] = (session[0], session[1], True)
        self._defer(lambda: self._remove_push(user_id))

    async def replace_recovery_codes(self, user_id: str, codes: list[str]) -> None:
        self.recovery_codes[user_id] = {hash_secret(code.casefold()) for code in codes}

    async def consume_recovery_code(self, user_id: str, code: str) -> bool:
        encoded = hash_secret(code.strip().casefold())
        values = self.recovery_codes.get(user_id, set())
        if encoded not in values:
            return False
        values.remove(encoded)
        return True

    async def save_password_reset_code(self, user_id: str, code: str, expires_at: datetime) -> None:
        self.password_reset_codes[user_id] = (hash_password_reset_code(code), expires_at, False)

    async def consume_password_reset_code(self, user_id: str, code: str) -> bool:
        value = self.password_reset_codes.get(user_id)
        if not value or value[0] != hash_password_reset_code(code) or value[2] or value[1] <= datetime.now(UTC):
            return False
        self.password_reset_codes[user_id] = (value[0], value[1], True)
        return True

    def clear(self) -> None:
        self.users.clear()
        self.emails.clear()
        self.sessions.clear()
        self.session_ids.clear()
        self.recovery_codes.clear()
        self.password_reset_codes.clear()
        self._lock = asyncio.Lock()
