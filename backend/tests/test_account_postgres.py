import asyncio
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.application.auth.rate_limit import AttemptBudget
from app.application.treatments.service import TreatmentApplicationService
from app.core.security import decode_token, hash_secret
from app.db.models import (
    AuditEventRow,
    AuthAttemptRow,
    DataDeletionRequestRow,
    DoseRow,
    IdempotencyKeyRow,
    LocalNotificationReceiptRow,
    NotificationDeliveryRow,
    NotificationPreferenceRow,
    PasswordResetCodeRow,
    PrescriptionItemRow,
    PrescriptionRow,
    PrivacyPreferenceRow,
    PushSubscriptionRow,
    RecoveryCodeRow,
    RefreshSessionRow,
    TreatmentRow,
    UserRow,
)
from app.db.session import _normalize_database_url
from app.infrastructure.persistence.sqlalchemy.account_retention import purge_account_metadata
from app.infrastructure.persistence.sqlalchemy.auth import SqlAlchemyAuthRepository
from app.infrastructure.persistence.sqlalchemy.auth_throttle import SqlAlchemyAuthThrottle
from app.infrastructure.persistence.sqlalchemy.treatments import SqlAlchemyTreatmentUnitOfWork
from app.repositories.prescriptions_repository import SqlAlchemyPrescriptionRepository
from app.repositories.push_repository import SqlAlchemyPushRepository, new_push_subscription
from app.schemas.auth import RegisterRequest
from app.schemas.receta import PrescriptionItemDraft, PrescriptionOcrDraft, PrescriptionSourceType
from app.services.auth_service import (
    AuthError,
    confirm_password_reset,
    create_password_reset,
    delete_account,
    login_user,
    logout_sessions,
    recover_account,
    refresh_access,
    register_user,
)
from test_calendar_regressions import payload as treatment_payload

PASSWORD = "Synthetic-password-123"


@pytest_asyncio.fixture
async def account_db():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL debe apuntar a una base desechable migrada.")
    engine = create_async_engine(_normalize_database_url(url))
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    repository = SqlAlchemyAuthRepository(sessions)
    email = f"account-{uuid4().hex}@example.com"
    result, refresh = await register_user(
        RegisterRequest(email=email, display_name="Synthetic", password=PASSWORD), repository
    )
    try:
        yield sessions, repository, result, refresh
    finally:
        async with sessions() as session, session.begin():
            await session.execute(delete(AuditEventRow).where(AuditEventRow.user_id == result.user.id))
            await session.execute(delete(UserRow).where(UserRow.id == result.user.id))
        await engine.dispose()


@pytest.mark.asyncio
async def test_refresh_rotation_is_atomic_under_concurrency(account_db):
    sessions, repository, result, original = account_db
    results = await asyncio.gather(
        refresh_access(original, repository), refresh_access(original, repository), return_exceptions=True
    )
    assert sum(isinstance(value, AuthError) for value in results) == 1
    tokens = next(value for value in results if not isinstance(value, Exception))
    session_id = decode_token(tokens[0].access_token, "access")["sid"]
    assert await repository.session_active(result.user.id, session_id)
    async with sessions() as session:
        assert (
            await session.scalar(
                select(func.count()).select_from(RefreshSessionRow).where(RefreshSessionRow.user_id == result.user.id)
            )
            == 1
        )


@pytest.mark.asyncio
async def test_registration_rolls_back_user_codes_and_session_on_failure(account_db, monkeypatch):
    sessions, repository, _, _ = account_db
    email = f"rollback-{uuid4().hex}@example.com"

    async def fail(*args, **kwargs):
        raise RuntimeError("synthetic fault")

    monkeypatch.setattr(SqlAlchemyAuthRepository, "save_refresh_session", fail)
    with pytest.raises(RuntimeError):
        await register_user(RegisterRequest(email=email, display_name="Synthetic", password=PASSWORD), repository)
    assert await repository.get_user_by_email(email) is None


@pytest.mark.asyncio
async def test_password_reset_failure_rolls_back_consumption_and_revocation(account_db, monkeypatch):
    _, repository, result, original = account_db
    owner, code = await create_password_reset(result.user.email, repository)
    original_update = SqlAlchemyAuthRepository.update_password

    async def fail(*args):
        raise RuntimeError("synthetic fault")

    monkeypatch.setattr(SqlAlchemyAuthRepository, "update_password", fail)
    with pytest.raises(RuntimeError):
        await confirm_password_reset(owner.email, code, "Updated-password-456", repository)
    assert await repository.session_active(owner.id, decode_token(result.access_token, "access")["sid"])
    monkeypatch.setattr(SqlAlchemyAuthRepository, "update_password", original_update)
    await confirm_password_reset(owner.email, code, "Updated-password-456", repository)
    assert not await repository.session_active(owner.id, decode_token(result.access_token, "access")["sid"])
    with pytest.raises(AuthError):
        await refresh_access(original, repository)
    with pytest.raises(AuthError):
        await recover_account(owner.email, result.recovery_codes[1], PASSWORD, repository)
    assert (await login_user(owner.email, "Updated-password-456", repository))[0].user.id == owner.id


@pytest.mark.asyncio
async def test_one_recovery_code_cannot_be_consumed_twice_concurrently(account_db):
    _, repository, result, _ = account_db
    attempts = await asyncio.gather(
        *[
            recover_account(result.user.email, result.recovery_codes[0], f"Synthetic-new-password-{index}", repository)
            for index in range(2)
        ],
        return_exceptions=True,
    )
    assert sum(isinstance(value, AuthError) for value in attempts) == 1


@pytest.mark.asyncio
async def test_logout_wins_over_any_concurrent_refresh(account_db):
    _, repository, result, original = account_db
    await asyncio.gather(
        refresh_access(original, repository), logout_sessions(repository, original, None), return_exceptions=True
    )
    assert not await repository.session_active(result.user.id, decode_token(result.access_token, "access")["sid"])
    with pytest.raises(AuthError):
        await refresh_access(original, repository)


@pytest.mark.asyncio
async def test_deletion_requests_are_idempotent_under_concurrency(account_db):
    from app.repositories.privacy_repository import SqlAlchemyPrivacyRepository

    sessions, _, result, _ = account_db
    repository = SqlAlchemyPrivacyRepository(sessions)
    requests = await asyncio.gather(*[repository.create_deletion_request(result.user.id) for _ in range(3)])
    assert len({request.id for request in requests}) == 1


@pytest.mark.asyncio
async def test_logout_removes_only_its_enrollment_and_blocks_late_enrollment(account_db):
    sessions, repository, result, _ = account_db
    another, _ = await login_user(result.user.email, PASSWORD, repository)
    first_sid = decode_token(result.access_token, "access")["sid"]
    second_sid = decode_token(another.access_token, "access")["sid"]
    push = SqlAlchemyPushRepository(sessions)
    for sid in [first_sid, second_sid]:
        await push.upsert(
            new_push_subscription(
                result.user.id, f"https://fcm.googleapis.com/send/{uuid4()}", "synthetic", "synthetic", None, sid
            )
        )
    async with repository.atomic() as transaction:
        await transaction.get_user(result.user.id)
        await transaction.revoke_session(result.user.id, first_sid)
    remaining = await push.list_for_user(result.user.id)
    assert len(remaining) == 1 and remaining[0].session_id == second_sid
    from app.repositories.push_repository import PushSubscriptionConflict

    with pytest.raises(PushSubscriptionConflict):
        await push.upsert(
            new_push_subscription(
                result.user.id, f"https://fcm.googleapis.com/send/{uuid4()}", "key", "auth", None, first_sid
            )
        )


@pytest.mark.asyncio
async def test_shared_throttle_enforces_budget_under_concurrency_without_raw_identifiers(account_db):
    sessions, _, _, _ = account_db
    key = uuid4().hex * 2
    now = datetime.now(UTC)
    budget = AttemptBudget(key, 123, int((now + timedelta(minutes=1)).timestamp()), 3)
    values = await asyncio.gather(*[SqlAlchemyAuthThrottle(sessions).allow([budget]) for _ in range(10)])
    assert sum(values) == 3
    async with sessions() as session:
        row = await session.get(AuthAttemptRow, (key, 123))
        assert row.attempts == 10
        await session.delete(row)
        await session.commit()


@pytest.mark.asyncio
async def test_account_deletion_cascades_all_personal_rows_and_preserves_other_account(account_db):
    sessions, repository, result, _ = account_db
    user_id, now = result.user.id, datetime.now(UTC)
    second, _ = await register_user(
        RegisterRequest(email=f"other-{uuid4().hex}@example.com", display_name="Other", password=PASSWORD), repository
    )
    service = TreatmentApplicationService(lambda: SqlAlchemyTreatmentUnitOfWork(sessions))
    treatment = await service.create_treatment(treatment_payload(), user_id)
    other_treatment = await service.create_treatment(treatment_payload(), second.user.id)
    dose = treatment.doses[0]
    sid = decode_token(result.access_token, "access")["sid"]
    subscription = await SqlAlchemyPushRepository(sessions).upsert(
        new_push_subscription(
            user_id, f"https://fcm.googleapis.com/send/{uuid4()}", "synthetic", "synthetic", None, sid
        )
    )
    prescriptions = SqlAlchemyPrescriptionRepository(sessions)
    scan_id = str(uuid4())
    await prescriptions.save_draft(
        user_id,
        PrescriptionOcrDraft(
            draft_id=scan_id,
            source_type=PrescriptionSourceType.manual,
            ocr_text="",
            items=[PrescriptionItemDraft(nombre_medicamento="Synthetic", dosis="Confirmed", confidence=1)],
            confidence=1,
        ),
    )
    await create_password_reset(result.user.email, repository)
    async with sessions() as session, session.begin():
        session.add_all(
            [
                PrivacyPreferenceRow(
                    user_id=user_id, retain_prescription_originals=False, retain_chat_history=False, updated_at=now
                ),
                DataDeletionRequestRow(id=str(uuid4()), user_id=user_id, requested_at=now, status="pending"),
                AuditEventRow(id=str(uuid4()), user_id=user_id, event_type="synthetic", outcome="ok", created_at=now),
                NotificationDeliveryRow(
                    id=str(uuid4()), user_id=user_id, dose_id=dose.id, subscription_id=subscription.id, status="queued"
                ),
                LocalNotificationReceiptRow(
                    user_id=user_id,
                    dose_id=dose.id,
                    device_id=str(uuid4()),
                    claim_token=str(uuid4()),
                    lease_expires_at=now,
                ),
                IdempotencyKeyRow(user_id=user_id, key="synthetic-key", resource_id=dose.id, created_at=now),
            ]
        )
    try:
        with pytest.raises(AuthError):
            await delete_account(user_id, "incorrect", repository)
        assert await repository.get_user(user_id)
        await delete_account(user_id, PASSWORD, repository)
        async with sessions() as session:
            for model in [
                UserRow,
                RefreshSessionRow,
                RecoveryCodeRow,
                PasswordResetCodeRow,
                TreatmentRow,
                DoseRow,
                NotificationPreferenceRow,
                PrescriptionRow,
                PushSubscriptionRow,
                NotificationDeliveryRow,
                LocalNotificationReceiptRow,
                IdempotencyKeyRow,
                PrivacyPreferenceRow,
                DataDeletionRequestRow,
                AuditEventRow,
            ]:
                column = model.id if model is UserRow else model.user_id
                assert await session.scalar(select(func.count()).select_from(model).where(column == user_id)) == 0, (
                    model.__tablename__
                )
            assert not (
                await session.scalars(select(PrescriptionItemRow).where(PrescriptionItemRow.prescription_id == scan_id))
            ).all()
            assert await session.get(TreatmentRow, other_treatment.treatment.id)
    finally:
        async with sessions() as session, session.begin():
            await session.execute(delete(UserRow).where(UserRow.id == second.user.id))


@pytest.mark.asyncio
async def test_retention_prunes_expired_security_metadata_not_clinical_history(account_db):
    sessions, repository, result, _ = account_db
    now, old = datetime.now(UTC), datetime.now(UTC) - timedelta(days=100)
    treatment = await TreatmentApplicationService(lambda: SqlAlchemyTreatmentUnitOfWork(sessions)).create_treatment(
        treatment_payload(), result.user.id
    )
    expired_sid, expired_reset, old_audit = str(uuid4()), str(uuid4()), str(uuid4())
    async with sessions() as session, session.begin():
        session.add_all(
            [
                RefreshSessionRow(
                    id=expired_sid,
                    user_id=result.user.id,
                    token_hash=hash_secret(expired_sid),
                    created_at=old,
                    expires_at=old,
                ),
                PasswordResetCodeRow(
                    id=expired_reset, user_id=result.user.id, code_hash="unused", created_at=old, expires_at=old
                ),
                AuditEventRow(
                    id=old_audit, user_id=result.user.id, event_type="synthetic", outcome="ok", created_at=old
                ),
            ]
        )
    await purge_account_metadata(sessions, now)
    async with sessions() as session:
        assert await session.get(RefreshSessionRow, expired_sid) is None
        assert await session.get(PasswordResetCodeRow, expired_reset) is None
        assert await session.get(AuditEventRow, old_audit) is None
        assert await session.get(TreatmentRow, treatment.treatment.id)
    assert await repository.session_active(result.user.id, decode_token(result.access_token, "access")["sid"])


@pytest.mark.asyncio
async def test_account_delete_failure_before_commit_rolls_back_cascades(account_db, monkeypatch):
    sessions, repository, result, _ = account_db
    service = TreatmentApplicationService(lambda: SqlAlchemyTreatmentUnitOfWork(sessions))
    treatment = await service.create_treatment(treatment_payload(), result.user.id)
    original = SqlAlchemyAuthRepository.delete_user

    async def fail(transaction, user_id):
        await original(transaction, user_id)
        raise RuntimeError("synthetic failure before commit")

    monkeypatch.setattr(SqlAlchemyAuthRepository, "delete_user", fail)
    with pytest.raises(RuntimeError):
        await delete_account(result.user.id, PASSWORD, repository)
    assert await repository.get_user(result.user.id)
    assert await service.get_treatment(treatment.treatment.id, result.user.id)
    assert await repository.session_active(result.user.id, decode_token(result.access_token, "access")["sid"])
