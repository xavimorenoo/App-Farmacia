"""Bounded retention of security/delivery metadata, never clinical history."""

from datetime import timedelta

from sqlalchemy import delete, or_, select, tuple_

from app.db.models import (
    AuditEventRow,
    AuthAttemptRow,
    DoseRow,
    LocalNotificationReceiptRow,
    NotificationDeliveryRow,
    PasswordResetCodeRow,
    PushSubscriptionRow,
    RefreshSessionRow,
)


async def purge_account_metadata(sessions, now, limit=1000):
    async with sessions() as session, session.begin():
        expired = (
            select(AuthAttemptRow.key, AuthAttemptRow.bucket)
            .where(AuthAttemptRow.expires_at < now - timedelta(days=1))
            .limit(limit)
        )
        await session.execute(
            delete(AuthAttemptRow).where(tuple_(AuthAttemptRow.key, AuthAttemptRow.bucket).in_(expired))
        )
        await session.execute(
            delete(PasswordResetCodeRow).where(
                PasswordResetCodeRow.id.in_(
                    select(PasswordResetCodeRow.id)
                    .where(PasswordResetCodeRow.expires_at < now - timedelta(days=1))
                    .limit(limit)
                )
            )
        )
        await session.execute(
            delete(AuditEventRow).where(
                AuditEventRow.id.in_(
                    select(AuditEventRow.id).where(AuditEventRow.created_at < now - timedelta(days=90)).limit(limit)
                )
            )
        )
        expired_receipts = (
            select(
                LocalNotificationReceiptRow.user_id,
                LocalNotificationReceiptRow.dose_id,
                LocalNotificationReceiptRow.device_id,
            )
            .where(LocalNotificationReceiptRow.lease_expires_at < now - timedelta(days=90))
            .limit(limit)
        )
        await session.execute(
            delete(LocalNotificationReceiptRow).where(
                tuple_(
                    LocalNotificationReceiptRow.user_id,
                    LocalNotificationReceiptRow.dose_id,
                    LocalNotificationReceiptRow.device_id,
                ).in_(expired_receipts)
            )
        )
        await session.execute(
            delete(NotificationDeliveryRow).where(
                NotificationDeliveryRow.id.in_(
                    select(NotificationDeliveryRow.id)
                    .join(DoseRow, DoseRow.id == NotificationDeliveryRow.dose_id)
                    .where(DoseRow.scheduled_at < now - timedelta(days=90))
                    .limit(limit)
                )
            )
        )
        expired_sessions = (
            select(RefreshSessionRow.id)
            .where(
                or_(
                    RefreshSessionRow.expires_at < now - timedelta(days=30),
                    RefreshSessionRow.revoked_at < now - timedelta(days=30),
                )
            )
            .limit(limit)
        )
        await session.execute(delete(PushSubscriptionRow).where(PushSubscriptionRow.session_id.in_(expired_sessions)))
        await session.execute(delete(RefreshSessionRow).where(RefreshSessionRow.id.in_(expired_sessions)))
