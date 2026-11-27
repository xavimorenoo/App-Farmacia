from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import PushSubscriptionRow, RefreshSessionRow, UserRow

MAX_SUBSCRIPTIONS = 20


class PushSubscriptionConflict(ValueError):
    pass


@dataclass(frozen=True)
class PushSubscriptionRecord:
    id: str
    user_id: str
    endpoint: str
    p256dh: str
    auth: str
    user_agent: str | None
    created_at: datetime
    last_used_at: datetime
    session_id: str | None = None


class PushRepository(ABC):
    @abstractmethod
    async def upsert(self, record: PushSubscriptionRecord) -> PushSubscriptionRecord: ...

    @abstractmethod
    async def delete(self, user_id: str, endpoint: str) -> bool: ...

    @abstractmethod
    async def list_for_user(self, user_id: str) -> list[PushSubscriptionRecord]: ...

    async def is_registered(self, user_id: str, endpoint: str) -> bool:
        return any(record.endpoint == endpoint for record in await self.list_for_user(user_id))


class InMemoryPushRepository(PushRepository):
    def __init__(self) -> None:
        self.records: dict[str, PushSubscriptionRecord] = {}

    async def upsert(self, record: PushSubscriptionRecord) -> PushSubscriptionRecord:
        existing = next((item for item in self.records.values() if item.endpoint == record.endpoint), None)
        if existing and existing.user_id != record.user_id:
            raise PushSubscriptionConflict(
                "Esta suscripcion ya esta vinculada a otra cuenta. Renueva la suscripcion del navegador."
            )
        if not existing and len(await self.list_for_user(record.user_id)) >= MAX_SUBSCRIPTIONS:
            raise PushSubscriptionConflict(
                "Se ha alcanzado el limite de dispositivos. Elimina una suscripcion antes de continuar."
            )
        if existing:
            record = PushSubscriptionRecord(**{**record.__dict__, "id": existing.id, "created_at": existing.created_at})
        self.records[record.id] = record
        return record

    async def delete(self, user_id: str, endpoint: str) -> bool:
        item = next(
            (record for record in self.records.values() if record.user_id == user_id and record.endpoint == endpoint),
            None,
        )
        if item is None:
            return False
        del self.records[item.id]
        return True

    async def list_for_user(self, user_id: str) -> list[PushSubscriptionRecord]:
        return [item for item in self.records.values() if item.user_id == user_id]

    def clear(self) -> None:
        self.records.clear()


class SqlAlchemyPushRepository(PushRepository):
    def __init__(self, session_factory: async_sessionmaker) -> None:
        self.session_factory = session_factory

    async def upsert(self, record: PushSubscriptionRecord) -> PushSubscriptionRecord:
        async with self.session_factory() as session:
            await session.scalar(select(UserRow.id).where(UserRow.id == record.user_id).with_for_update())
            if record.session_id is not None and not await session.scalar(
                select(RefreshSessionRow.id).where(
                    RefreshSessionRow.id == record.session_id,
                    RefreshSessionRow.user_id == record.user_id,
                    RefreshSessionRow.revoked_at.is_(None),
                    RefreshSessionRow.expires_at > datetime.now(UTC),
                )
            ):
                raise PushSubscriptionConflict("La sesion ha caducado. Inicia sesion de nuevo.")
            row = await session.scalar(
                select(PushSubscriptionRow).where(PushSubscriptionRow.endpoint == record.endpoint)
            )
            if row is None:
                count = len(
                    (
                        await session.scalars(
                            select(PushSubscriptionRow.id).where(PushSubscriptionRow.user_id == record.user_id)
                        )
                    ).all()
                )
                if count >= MAX_SUBSCRIPTIONS:
                    raise PushSubscriptionConflict(
                        "Se ha alcanzado el limite de dispositivos. Elimina una suscripcion antes de continuar."
                    )
            values = record.__dict__
            updated = await session.execute(
                insert(PushSubscriptionRow)
                .values(**values)
                .on_conflict_do_update(
                    index_elements=["endpoint"],
                    set_={
                        field: values[field] for field in ["p256dh", "auth", "user_agent", "last_used_at", "session_id"]
                    },
                    where=PushSubscriptionRow.user_id == record.user_id,
                )
                .returning(PushSubscriptionRow.id, PushSubscriptionRow.created_at)
            )
            saved = updated.first()
            if saved is None:
                raise PushSubscriptionConflict(
                    "Esta suscripcion ya esta vinculada a otra cuenta. Renueva la suscripcion del navegador."
                )
            await session.commit()
            return PushSubscriptionRecord(**{**values, "id": saved.id, "created_at": saved.created_at})

    async def delete(self, user_id: str, endpoint: str) -> bool:
        async with self.session_factory() as session:
            result = await session.execute(
                delete(PushSubscriptionRow).where(
                    PushSubscriptionRow.user_id == user_id, PushSubscriptionRow.endpoint == endpoint
                )
            )
            await session.commit()
            return bool(result.rowcount)

    async def list_for_user(self, user_id: str) -> list[PushSubscriptionRecord]:
        async with self.session_factory() as session:
            rows = (
                await session.scalars(select(PushSubscriptionRow).where(PushSubscriptionRow.user_id == user_id))
            ).all()
            return [
                PushSubscriptionRecord(
                    **{column: getattr(row, column) for column in PushSubscriptionRecord.__annotations__}
                )
                for row in rows
            ]


def new_push_subscription(
    user_id: str, endpoint: str, p256dh: str, auth: str, user_agent: str | None, session_id: str | None = None
) -> PushSubscriptionRecord:
    now = datetime.now(UTC)
    return PushSubscriptionRecord(
        id=str(uuid4()),
        user_id=user_id,
        endpoint=endpoint,
        p256dh=p256dh,
        auth=auth,
        user_agent=user_agent,
        created_at=now,
        last_used_at=now,
        session_id=session_id,
    )
