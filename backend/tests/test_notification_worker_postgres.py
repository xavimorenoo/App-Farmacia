import asyncio
import os
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
import pytest_asyncio
from pywebpush import WebPushException
from requests import Response
from sqlalchemy import delete, insert, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.application.treatments.service import TreatmentApplicationService
from app.db.models import DoseRow, NotificationDeliveryRow, PushSubscriptionRow, RefreshSessionRow, UserRow
from app.application.notifications.delivery import PushResult, deliver_notifications
from app.infrastructure.persistence.sqlalchemy.push_deliveries import SqlAlchemyDeliveryQueue
from app.repositories.push_repository import PushSubscriptionConflict, SqlAlchemyPushRepository, new_push_subscription
from app.db.session import _normalize_database_url
from app.infrastructure.persistence.sqlalchemy.treatments import SqlAlchemyTreatmentUnitOfWork
from app.workers import notification_worker as worker
from test_calendar_regressions import payload


@pytest_asyncio.fixture
async def notification_db(monkeypatch):
    url = os.getenv("TEST_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not url:
        pytest.skip("Define TEST_DATABASE_URL para probar el worker PostgreSQL.")
    engine = create_async_engine(_normalize_database_url(url))
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    user = str(uuid4())
    now = [datetime(2030, 1, 1, 12, tzinfo=UTC)]

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return now[0]

    async with engine.begin() as connection:
        await connection.execute(
            insert(UserRow).values(
                id=user,
                email=f"push-{user}@example.invalid",
                display_name="Prueba sintetica",
                password_hash="not-used",
                role="user",
                timezone="Europe/Madrid",
                is_active=True,
                created_at=now[0],
                updated_at=now[0],
            )
        )
    service = TreatmentApplicationService(lambda: SqlAlchemyTreatmentUnitOfWork(sessions), clock=lambda: now[0])
    created = await service.create_treatment(
        payload(start_date=date(2030, 1, 1), end_date=date(2030, 1, 1), specific_times=["13:00"]), user
    )
    await service.update_notification_preferences({"enabled": True}, user, "Europe/Madrid")
    subscription = str(uuid4())
    login_session = str(uuid4())
    async with engine.begin() as connection:
        await connection.execute(
            insert(RefreshSessionRow).values(
                id=login_session,
                user_id=user,
                token_hash=uuid4().hex,
                created_at=now[0],
                expires_at=now[0] + timedelta(days=30),
            )
        )
        await connection.execute(
            insert(PushSubscriptionRow).values(
                id=subscription,
                user_id=user,
                session_id=login_session,
                endpoint=f"https://fcm.googleapis.com/fcm/send/{subscription}",
                p256dh="synthetic-key",
                auth="synthetic-auth",
                created_at=now[0],
                last_used_at=now[0],
            )
        )
    sender = Mock()
    monkeypatch.setattr(worker, "webpush", sender)
    monkeypatch.setattr(worker, "resolve_public_host", lambda host: None)
    monkeypatch.setattr(worker, "datetime", FrozenDateTime)
    monkeypatch.setattr(worker, "get_session_factory", lambda: sessions)
    monkeypatch.setattr(
        worker,
        "get_settings",
        lambda: SimpleNamespace(
            vapid_public_key="mock", vapid_private_key="mock", vapid_subject="mailto:test@example.com"
        ),
    )
    try:
        yield SimpleNamespace(
            sessions=sessions,
            service=service,
            user=user,
            dose=created.doses[0],
            subscription=subscription,
            sender=sender,
            now=now,
            login_session=login_session,
        )
    finally:
        async with engine.begin() as connection:
            await connection.execute(delete(UserRow).where(UserRow.id == user))
        await engine.dispose()


def unavailable():
    response = Response()
    response.status_code = 503
    return WebPushException("Synthetic temporary provider failure", response=response)


@pytest.mark.asyncio
async def test_transient_failure_can_be_retried(notification_db):
    db = notification_db
    db.sender.side_effect = [unavailable(), None]
    assert await worker.run_once() == 0
    db.now[0] += timedelta(minutes=2)
    assert await worker.run_once() == 1
    assert db.sender.call_count == 2


@pytest.mark.asyncio
async def test_success_on_one_subscription_does_not_suppress_retry_on_another(notification_db):
    db = notification_db
    second = str(uuid4())
    async with db.sessions() as session:
        session.add(
            PushSubscriptionRow(
                id=second,
                user_id=db.user,
                session_id=db.login_session,
                endpoint=f"https://fcm.googleapis.com/fcm/send/{second}",
                p256dh="synthetic-key",
                auth="synthetic-auth",
                created_at=db.now[0],
                last_used_at=db.now[0],
            )
        )
        await session.commit()
    failed = False

    def send(**kwargs):
        nonlocal failed
        if kwargs["subscription_info"]["endpoint"].endswith(second) and not failed:
            failed = True
            raise unavailable()

    db.sender.side_effect = send
    assert await worker.run_once() == 1
    async with db.sessions() as session:
        saved = await session.get(DoseRow, db.dose.id)
        assert not saved.notification_sent and saved.version == db.dose.version
    db.now[0] += timedelta(minutes=2)
    assert await worker.run_once() == 1
    assert db.sender.call_count == 3


@pytest.mark.asyncio
async def test_abandoned_pending_delivery_is_recoverable(notification_db):
    db = notification_db
    async with db.sessions() as session:
        session.add(
            NotificationDeliveryRow(
                id=str(uuid4()),
                user_id=db.user,
                dose_id=db.dose.id,
                subscription_id=db.subscription,
                status="pending",
                attempted_at=db.now[0] - timedelta(minutes=10),
            )
        )
        await session.commit()
    assert await worker.run_once() == 1


@pytest.mark.asyncio
async def test_two_workers_do_not_send_the_same_delivery_concurrently(notification_db):
    db = notification_db
    results = await asyncio.gather(worker.run_once(), worker.run_once(), return_exceptions=True)
    assert not any(isinstance(value, Exception) for value in results)
    assert sum(results) == 1
    assert db.sender.call_count == 1


@pytest.mark.asyncio
async def test_claim_is_exclusive_and_an_old_lease_cannot_overwrite_a_new_one(notification_db):
    db = notification_db
    queue = SqlAlchemyDeliveryQueue(db.sessions)
    await queue.prepare(db.now[0])
    first, second = await asyncio.gather(queue.claim(db.now[0]), queue.claim(db.now[0]))
    old = first or second
    assert old is not None and (first is None or second is None)
    assert await queue.is_current(old, db.now[0])
    db.now[0] += timedelta(minutes=2)
    new = await queue.claim(db.now[0])
    assert new.id == old.id and new.lease_token != old.lease_token and new.attempt_count == 2
    assert not await queue.finish(old, PushResult("sent"), db.now[0])
    assert await queue.finish(new, PushResult("sent"), db.now[0])
    assert await queue.claim(db.now[0]) is None


@pytest.mark.asyncio
async def test_backoff_limit_and_error_redaction(notification_db):
    db = notification_db
    db.sender.side_effect = unavailable()
    for attempt in range(1, 6):
        assert await worker.run_once() == 0
        async with db.sessions() as session:
            delivery = await session.scalar(
                select(NotificationDeliveryRow).where(NotificationDeliveryRow.user_id == db.user)
            )
            assert delivery.attempt_count == attempt
            assert delivery.error == "http_503"
            assert delivery.status == ("failed" if attempt == 5 else "retry")
            assert delivery.lease_token is None
            if attempt < 5:
                assert delivery.next_attempt_at == db.now[0] + timedelta(seconds=30 * 2 ** (attempt - 1))
        assert await worker.run_once() == 0  # Not before next_attempt_at.
        db.now[0] += timedelta(seconds=30 * 2 ** (attempt - 1))
    assert db.sender.call_count == 5


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [404, 410])
async def test_expired_subscription_is_deleted_without_suppressing_other_devices(notification_db, status):
    db = notification_db
    second = str(uuid4())
    async with db.sessions() as session:
        session.add(
            PushSubscriptionRow(
                id=second,
                user_id=db.user,
                session_id=db.login_session,
                endpoint=f"https://fcm.googleapis.com/fcm/send/{second}",
                p256dh="synthetic-key",
                auth="synthetic-auth",
                created_at=db.now[0],
                last_used_at=db.now[0],
            )
        )
        await session.commit()

    def send(**kwargs):
        if kwargs["subscription_info"]["endpoint"].endswith(db.subscription):
            response = Response()
            response.status_code = status
            raise WebPushException("Do not persist this endpoint or provider text", response=response)

    db.sender.side_effect = send
    assert await worker.run_once() == 1
    async with db.sessions() as session:
        assert await session.get(PushSubscriptionRow, db.subscription) is None
        assert await session.get(PushSubscriptionRow, second) is not None
    assert db.sender.call_count == 2


@pytest.mark.asyncio
async def test_new_device_is_not_suppressed_by_the_legacy_dose_flag(notification_db):
    db = notification_db
    assert await worker.run_once() == 1
    async with db.sessions() as session:
        saved = await session.get(DoseRow, db.dose.id)
        assert saved.notification_sent and saved.version == db.dose.version
    repository = SqlAlchemyPushRepository(db.sessions)
    await repository.upsert(
        new_push_subscription(
            db.user, f"https://fcm.googleapis.com/fcm/send/{uuid4()}", "key", "auth", None, db.login_session
        )
    )
    assert await worker.run_once() == 1
    assert db.sender.call_count == 2
    async with db.sessions() as session:
        saved = await session.get(DoseRow, db.dose.id)
        assert saved.notification_sent and saved.version == db.dose.version


@pytest.mark.asyncio
async def test_opt_out_cancels_and_opt_in_requeues_only_within_window(notification_db):
    db = notification_db
    queue = SqlAlchemyDeliveryQueue(db.sessions)
    await queue.prepare(db.now[0])
    await db.service.update_notification_preferences({"enabled": False}, db.user, "Europe/Madrid")
    assert await worker.run_once() == 0
    async with db.sessions() as session:
        assert (
            await session.scalar(
                select(NotificationDeliveryRow.status).where(NotificationDeliveryRow.user_id == db.user)
            )
        ) == "cancelled"
    await db.service.update_notification_preferences({"enabled": True}, db.user, "Europe/Madrid")
    assert await worker.run_once() == 1
    assert db.sender.call_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["expired", "taken", "reminders_off"])
async def test_recheck_blocks_stale_or_opted_out_jobs(notification_db, change):
    db = notification_db
    queue = SqlAlchemyDeliveryQueue(db.sessions)
    await queue.prepare(db.now[0])
    job = await queue.claim(db.now[0])
    if change == "expired":
        db.now[0] += timedelta(minutes=30)
    else:
        async with db.sessions() as session:
            values = {"status": "taken"} if change == "taken" else {"notification_scheduled": False}
            await session.execute(update(DoseRow).where(DoseRow.id == db.dose.id).values(**values))
            await session.commit()
    assert not await queue.is_current(job, db.now[0])
    assert await worker.run_once() == 0
    assert not db.sender.called


@pytest.mark.asyncio
async def test_local_claims_are_scoped_exclusive_and_idempotent(notification_db):
    db = notification_db
    device, other = str(uuid4()), str(uuid4())
    results = await asyncio.gather(
        *[db.service.claim_local_notification(db.dose.id, db.user, "Europe/Madrid", device) for _ in range(2)],
        return_exceptions=True,
    )
    assert len([value for value in results if isinstance(value, str)]) == 1
    token = next(value for value in results if isinstance(value, str))
    assert await db.service.list_due_notifications(db.user, "Europe/Madrid", device) == []
    assert len(await db.service.list_due_notifications(db.user, "Europe/Madrid", other)) == 1
    assert await db.service.claim_local_notification(db.dose.id, str(uuid4()), "Europe/Madrid", other) is None
    assert await db.service.mark_notification_sent(db.dose.id, db.user, device, token)
    assert await db.service.mark_notification_sent(db.dose.id, db.user, device, token)
    assert await worker.run_once() == 1  # Foreground ack did not suppress Web Push.


@pytest.mark.asyncio
async def test_enrollment_is_stable_and_cannot_be_stolen(notification_db):
    db = notification_db
    repository = SqlAlchemyPushRepository(db.sessions)
    endpoint = f"https://fcm.googleapis.com/fcm/send/{db.subscription}"
    updated = await asyncio.gather(
        *[repository.upsert(new_push_subscription(db.user, endpoint, f"key-{n}", "auth", None)) for n in range(2)]
    )
    assert {item.id for item in updated} == {db.subscription}
    other = str(uuid4())
    async with db.sessions() as session:
        session.add(
            UserRow(
                id=other,
                email=f"{other}@example.invalid",
                display_name="Sintetico",
                password_hash="unused",
                timezone="UTC",
                role="user",
                is_active=True,
                created_at=db.now[0],
                updated_at=db.now[0],
            )
        )
        await session.commit()
    try:
        with pytest.raises(PushSubscriptionConflict):
            await repository.upsert(new_push_subscription(other, endpoint, "key", "auth", None))
        assert not await repository.is_registered(other, endpoint)
        assert not await repository.delete(other, endpoint)
        assert await repository.is_registered(db.user, endpoint)
    finally:
        async with db.sessions() as session:
            await session.execute(delete(UserRow).where(UserRow.id == other))
            await session.commit()


@pytest.mark.asyncio
async def test_second_worker_cannot_send_while_first_is_in_network_io(notification_db):
    db = notification_db
    queue = SqlAlchemyDeliveryQueue(db.sessions)
    started, release = asyncio.Event(), asyncio.Event()
    sends = []

    async def sender(job):
        sends.append(job.id)
        started.set()
        await release.wait()
        return PushResult("sent")

    first = asyncio.create_task(deliver_notifications(queue, sender, lambda: db.now[0]))
    try:
        await asyncio.wait_for(started.wait(), timeout=5)
        assert await deliver_notifications(queue, sender, lambda: db.now[0]) == 0
    finally:
        release.set()
        assert await first == 1
    assert len(sends) == 1


@pytest.mark.asyncio
async def test_local_abandoned_claim_recovers_and_rejects_the_old_ack(notification_db):
    from app.application.treatments.service import TreatmentConflictError

    db = notification_db
    device = str(uuid4())
    old = await db.service.claim_local_notification(db.dose.id, db.user, "Europe/Madrid", device)
    db.now[0] += timedelta(minutes=2)
    new = await db.service.claim_local_notification(db.dose.id, db.user, "Europe/Madrid", device)
    assert old != new
    with pytest.raises(TreatmentConflictError):
        await db.service.mark_notification_sent(db.dose.id, db.user, device, old)
    assert await db.service.mark_notification_sent(db.dose.id, db.user, device, new)


@pytest.mark.asyncio
async def test_concurrent_enrollment_does_not_exceed_the_device_limit(notification_db):
    db = notification_db
    repository = SqlAlchemyPushRepository(db.sessions)
    for _ in range(18):
        await repository.upsert(
            new_push_subscription(db.user, f"https://fcm.googleapis.com/send/{uuid4()}", "key", "auth", None)
        )
    results = await asyncio.gather(
        *[
            repository.upsert(
                new_push_subscription(db.user, f"https://fcm.googleapis.com/send/{uuid4()}", "key", "auth", None)
            )
            for _ in range(2)
        ],
        return_exceptions=True,
    )
    assert len([value for value in results if isinstance(value, PushSubscriptionConflict)]) == 1
    assert len(await repository.list_for_user(db.user)) == 20


@pytest.mark.asyncio
async def test_gone_result_cannot_revoke_a_subscription_renewed_during_http(notification_db):
    db = notification_db
    queue = SqlAlchemyDeliveryQueue(db.sessions)
    await queue.prepare(db.now[0])
    job = await queue.claim(db.now[0])
    repository = SqlAlchemyPushRepository(db.sessions)
    await repository.upsert(
        new_push_subscription(db.user, job.endpoint, "renewed-key", "renewed-auth", None, db.login_session)
    )
    assert not await queue.is_current(job, db.now[0])
    assert await queue.finish(job, PushResult("gone", "http_410"), db.now[0])
    assert await repository.is_registered(db.user, job.endpoint)
    db.now[0] += timedelta(seconds=30)
    next_job = await queue.claim(db.now[0])
    assert next_job.subscription_id == job.subscription_id and next_job.p256dh == "renewed-key"
