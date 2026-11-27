from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import DataDeletionRequestRow, PrivacyPreferenceRow, UserRow
from app.schemas.privacy import DataDeletionRequest, PrivacyPreferences


class PrivacyRepository(ABC):
    @abstractmethod
    async def get_preferences(self, user_id: str) -> PrivacyPreferences: ...

    @abstractmethod
    async def save_preferences(self, user_id: str, preferences: PrivacyPreferences) -> PrivacyPreferences: ...

    @abstractmethod
    async def get_deletion_request(self, user_id: str) -> DataDeletionRequest | None: ...

    @abstractmethod
    async def create_deletion_request(self, user_id: str) -> DataDeletionRequest: ...


class InMemoryPrivacyRepository(PrivacyRepository):
    def __init__(self) -> None:
        self.preferences: dict[str, PrivacyPreferences] = {}
        self.requests: dict[str, DataDeletionRequest] = {}

    async def get_preferences(self, user_id: str) -> PrivacyPreferences:
        return self.preferences.get(user_id, PrivacyPreferences())

    async def save_preferences(self, user_id: str, preferences: PrivacyPreferences) -> PrivacyPreferences:
        self.preferences[user_id] = preferences
        return preferences

    async def get_deletion_request(self, user_id: str) -> DataDeletionRequest | None:
        return self.requests.get(user_id)

    async def create_deletion_request(self, user_id: str) -> DataDeletionRequest:
        existing = self.requests.get(user_id)
        if existing and existing.status == "pending":
            return existing
        request = DataDeletionRequest(
            id=str(uuid4()),
            status="pending",
            requested_at=datetime.now(UTC),
        )
        self.requests[user_id] = request
        return request

    def clear(self) -> None:
        self.preferences.clear()
        self.requests.clear()


class SqlAlchemyPrivacyRepository(PrivacyRepository):
    def __init__(self, session_factory: async_sessionmaker) -> None:
        self.session_factory = session_factory

    async def get_preferences(self, user_id: str) -> PrivacyPreferences:
        async with self.session_factory() as session:
            row = await session.get(PrivacyPreferenceRow, user_id)
            if row is None:
                return PrivacyPreferences()
            return PrivacyPreferences(
                retain_prescription_originals=False,
                retain_chat_history=False,
                updated_at=row.updated_at,
            )

    async def save_preferences(self, user_id: str, preferences: PrivacyPreferences) -> PrivacyPreferences:
        async with self.session_factory() as session:
            row = await session.get(PrivacyPreferenceRow, user_id)
            values = {
                "retain_prescription_originals": False,
                "retain_chat_history": False,
                "updated_at": preferences.updated_at or datetime.now(UTC),
            }
            if row is None:
                session.add(PrivacyPreferenceRow(user_id=user_id, **values))
            else:
                for key, value in values.items():
                    setattr(row, key, value)
            await session.commit()
        return PrivacyPreferences(**values)

    async def get_deletion_request(self, user_id: str) -> DataDeletionRequest | None:
        async with self.session_factory() as session:
            row = await session.scalar(
                select(DataDeletionRequestRow)
                .where(DataDeletionRequestRow.user_id == user_id)
                .order_by(DataDeletionRequestRow.requested_at.desc())
                .limit(1)
            )
            return _to_request(row)

    async def create_deletion_request(self, user_id: str) -> DataDeletionRequest:
        async with self.session_factory() as session, session.begin():
            await session.scalar(select(UserRow.id).where(UserRow.id == user_id).with_for_update())
            existing = await session.scalar(
                select(DataDeletionRequestRow)
                .where(DataDeletionRequestRow.user_id == user_id, DataDeletionRequestRow.status == "pending")
                .order_by(DataDeletionRequestRow.requested_at.desc())
                .limit(1)
            )
            if existing:
                return _to_request(existing)
            request = DataDeletionRequest(id=str(uuid4()), status="pending", requested_at=datetime.now(UTC))
            session.add(DataDeletionRequestRow(user_id=user_id, **request.model_dump()))
        return request


def _to_request(row: DataDeletionRequestRow | None) -> DataDeletionRequest | None:
    if row is None:
        return None
    return DataDeletionRequest(
        id=row.id,
        status=row.status,
        requested_at=row.requested_at,
        completed_at=row.completed_at,
    )
