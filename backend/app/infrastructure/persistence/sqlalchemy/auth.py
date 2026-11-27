from contextlib import asynccontextmanager
from copy import copy
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.application.auth.ports import AuthRepository
from app.core.security import hash_password_reset_code, hash_secret
from app.db.models import (
    AuditEventRow,
    PasswordResetCodeRow,
    PushSubscriptionRow,
    RecoveryCodeRow,
    RefreshSessionRow,
    UserRow,
)
from app.domain.auth.entities import AuthUser


class SqlAlchemyAuthRepository(AuthRepository):
    def __init__(self, session_factory: async_sessionmaker) -> None:
        self.session_factory = session_factory
        self._bound = None

    @asynccontextmanager
    async def atomic(self):
        async with self.session_factory() as session, session.begin():
            bound = copy(self)
            bound._bound = session
            yield bound

    @asynccontextmanager
    async def _session(self):
        if self._bound is not None:
            yield self._bound
        else:
            async with self.session_factory() as session:
                yield session

    async def _finish(self, session):
        if self._bound is not None:
            await session.flush()
        else:
            await session.commit()

    async def session_active(self, user_id, session_id):
        async with self._session() as session:
            return bool(
                await session.scalar(
                    select(RefreshSessionRow.id).where(
                        RefreshSessionRow.id == session_id,
                        RefreshSessionRow.user_id == user_id,
                        RefreshSessionRow.revoked_at.is_(None),
                        RefreshSessionRow.expires_at > datetime.now(UTC),
                    )
                )
            )

    async def rotate_session(self, user_id, session_id, old_jti, new_jti):
        async with self._session() as session:
            result = await session.execute(
                update(RefreshSessionRow)
                .where(
                    RefreshSessionRow.id == session_id,
                    RefreshSessionRow.user_id == user_id,
                    RefreshSessionRow.token_hash == hash_secret(old_jti),
                    RefreshSessionRow.revoked_at.is_(None),
                    RefreshSessionRow.expires_at > datetime.now(UTC),
                )
                .values(token_hash=hash_secret(new_jti))
                .returning(RefreshSessionRow.id)
            )
            rotated = result.scalar_one_or_none() is not None
            await self._finish(session)
            return rotated

    async def revoke_session(self, user_id, session_id):
        async with self._session() as session:
            await session.execute(
                update(RefreshSessionRow)
                .where(RefreshSessionRow.id == session_id, RefreshSessionRow.user_id == user_id)
                .values(revoked_at=datetime.now(UTC))
            )
            await session.execute(
                delete(PushSubscriptionRow).where(
                    PushSubscriptionRow.user_id == user_id,
                    (PushSubscriptionRow.session_id == session_id) | PushSubscriptionRow.session_id.is_(None),
                )
            )
            await self._finish(session)

    async def delete_user(self, user_id):
        async with self._session() as session:
            await session.execute(delete(AuditEventRow).where(AuditEventRow.user_id == user_id))
            await session.execute(delete(UserRow).where(UserRow.id == user_id))
            await self._finish(session)

    async def create_user(self, user: AuthUser) -> AuthUser:
        async with self._session() as session:
            existing = await session.scalar(select(UserRow).where(UserRow.email == user.email))
            if existing:
                raise ValueError("Ya existe una cuenta con ese correo.")
            session.add(UserRow(**{key: value for key, value in user.__dict__.items() if key != "session_id"}))
            try:
                await self._finish(session)
            except IntegrityError as exc:
                await session.rollback()
                raise ValueError("Ya existe una cuenta con ese correo.") from exc
        return user

    async def get_user_by_email(self, email: str) -> AuthUser | None:
        async with self._session() as session:
            query = select(UserRow).where(UserRow.email == email.casefold())
            row = await session.scalar(query.with_for_update() if self._bound is not None else query)
            return _to_auth_user(row)

    async def get_user(self, user_id: str) -> AuthUser | None:
        async with self._session() as session:
            query = select(UserRow).where(UserRow.id == user_id)
            row = await session.scalar(query.with_for_update() if self._bound is not None else query)
            return _to_auth_user(row)

    async def update_password(self, user_id: str, password_hash: str) -> None:
        async with self._session() as session:
            await session.execute(delete(PasswordResetCodeRow).where(PasswordResetCodeRow.user_id == user_id))
            await session.execute(
                update(UserRow)
                .where(UserRow.id == user_id)
                .values(password_hash=password_hash, updated_at=datetime.now(UTC))
            )
            await self._finish(session)

    async def save_refresh_session(
        self, user_id: str, jti: str, expires_at: datetime, session_id: str | None = None
    ) -> None:
        async with self._session() as session:
            session.add(
                RefreshSessionRow(
                    id=session_id or str(uuid4()),
                    user_id=user_id,
                    token_hash=hash_secret(jti),
                    expires_at=expires_at,
                    created_at=datetime.now(UTC),
                    revoked_at=None,
                )
            )
            await self._finish(session)

    async def consume_refresh_session(self, user_id: str, jti: str) -> bool:
        now = datetime.now(UTC)
        async with self._session() as session:
            result = await session.execute(
                update(RefreshSessionRow)
                .where(
                    RefreshSessionRow.user_id == user_id,
                    RefreshSessionRow.token_hash == hash_secret(jti),
                    RefreshSessionRow.revoked_at.is_(None),
                    RefreshSessionRow.expires_at > now,
                )
                .values(revoked_at=now)
                .returning(RefreshSessionRow.id)
            )
            await self._finish(session)
            return result.scalar_one_or_none() is not None

    async def revoke_user_sessions(self, user_id: str) -> None:
        async with self._session() as session:
            await session.execute(delete(PushSubscriptionRow).where(PushSubscriptionRow.user_id == user_id))
            await session.execute(
                update(RefreshSessionRow)
                .where(RefreshSessionRow.user_id == user_id, RefreshSessionRow.revoked_at.is_(None))
                .values(revoked_at=datetime.now(UTC))
            )
            await self._finish(session)

    async def replace_recovery_codes(self, user_id: str, codes: list[str]) -> None:
        now = datetime.now(UTC)
        async with self._session() as session:
            await session.execute(delete(RecoveryCodeRow).where(RecoveryCodeRow.user_id == user_id))
            session.add_all(
                RecoveryCodeRow(
                    id=str(uuid4()),
                    user_id=user_id,
                    code_hash=hash_secret(code.casefold()),
                    used_at=None,
                    created_at=now,
                )
                for code in codes
            )
            await self._finish(session)

    async def consume_recovery_code(self, user_id: str, code: str) -> bool:
        now = datetime.now(UTC)
        async with self._session() as session:
            result = await session.execute(
                update(RecoveryCodeRow)
                .where(
                    RecoveryCodeRow.user_id == user_id,
                    RecoveryCodeRow.code_hash == hash_secret(code.strip().casefold()),
                    RecoveryCodeRow.used_at.is_(None),
                )
                .values(used_at=now)
                .returning(RecoveryCodeRow.id)
            )
            await self._finish(session)
            return result.scalar_one_or_none() is not None

    async def save_password_reset_code(self, user_id: str, code: str, expires_at: datetime) -> None:
        async with self._session() as session:
            await session.execute(delete(PasswordResetCodeRow).where(PasswordResetCodeRow.user_id == user_id))
            session.add(
                PasswordResetCodeRow(
                    id=str(uuid4()),
                    user_id=user_id,
                    code_hash=hash_password_reset_code(code),
                    expires_at=expires_at,
                    used_at=None,
                    created_at=datetime.now(UTC),
                )
            )
            await self._finish(session)

    async def consume_password_reset_code(self, user_id: str, code: str) -> bool:
        now = datetime.now(UTC)
        async with self._session() as session:
            result = await session.execute(
                update(PasswordResetCodeRow)
                .where(
                    PasswordResetCodeRow.user_id == user_id,
                    PasswordResetCodeRow.code_hash == hash_password_reset_code(code),
                    PasswordResetCodeRow.used_at.is_(None),
                    PasswordResetCodeRow.expires_at > now,
                )
                .values(used_at=now)
                .returning(PasswordResetCodeRow.id)
            )
            await self._finish(session)
            return result.scalar_one_or_none() is not None


def _to_auth_user(row: UserRow | None) -> AuthUser | None:
    if row is None:
        return None
    return AuthUser(
        id=row.id,
        email=row.email,
        display_name=row.display_name,
        password_hash=row.password_hash,
        role=row.role,
        timezone=row.timezone,
        is_active=row.is_active,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )
