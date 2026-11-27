from datetime import timedelta
from uuid import uuid4

from sqlalchemy import and_, case, delete, exists, or_, select, update
from sqlalchemy.dialects.postgresql import insert

from app.application.notifications.delivery import PushJob, PushResult
from app.db.models import (
    DoseRow,
    NotificationDeliveryRow as Delivery,
    NotificationPreferenceRow as Preference,
    PushSubscriptionRow as Subscription,
    RefreshSessionRow,
    TreatmentRow,
    UserRow,
)
from app.domain.notifications.policy import DELIVERY_LEASE, MAX_ATTEMPTS, OVERDUE_WINDOW
from app.infrastructure.persistence.sqlalchemy.notification_policy import due_conditions

ACTIVE = ("queued", "retry", "sending", "pending")


def subscription_session_active(now):
    return exists(
        select(RefreshSessionRow.id)
        .join(UserRow, UserRow.id == RefreshSessionRow.user_id)
        .where(
            RefreshSessionRow.id == Subscription.session_id,
            RefreshSessionRow.user_id == Subscription.user_id,
            RefreshSessionRow.revoked_at.is_(None),
            RefreshSessionRow.expires_at > now,
            UserRow.is_active.is_(True),
        )
    )


class SqlAlchemyDeliveryQueue:
    def __init__(self, session_factory):
        self._sessions = session_factory

    @staticmethod
    def _eligible(now):
        return (
            select(DoseRow.id)
            .join(TreatmentRow, TreatmentRow.id == DoseRow.treatment_id)
            .join(Preference, Preference.user_id == DoseRow.user_id)
            .where(Preference.enabled.is_(True), due_conditions(now))
        )

    async def prepare(self, now):
        async with self._sessions() as session:
            needs_maintenance = exists(
                select(Delivery.id)
                .join(DoseRow, DoseRow.id == Delivery.dose_id)
                .where(
                    DoseRow.treatment_id == TreatmentRow.id,
                    or_(
                        and_(
                            Delivery.status.in_(ACTIVE),
                            or_(
                                DoseRow.scheduled_at <= now - OVERDUE_WINDOW,
                                ~Delivery.dose_id.in_(self._eligible(now)),
                                and_(
                                    Delivery.attempt_count >= MAX_ATTEMPTS,
                                    or_(Delivery.lease_expires_at.is_(None), Delivery.lease_expires_at <= now),
                                ),
                            ),
                        ),
                        and_(
                            Delivery.status == "cancelled",
                            Delivery.attempt_count < MAX_ATTEMPTS,
                            Delivery.dose_id.in_(self._eligible(now)),
                        ),
                    ),
                )
            )
            ready = exists(
                select(DoseRow.id)
                .join(Preference, Preference.user_id == DoseRow.user_id)
                .join(Subscription, Subscription.user_id == DoseRow.user_id)
                .where(
                    DoseRow.treatment_id == TreatmentRow.id,
                    Preference.enabled.is_(True),
                    due_conditions(now),
                    subscription_session_active(now),
                    ~exists(
                        select(Delivery.id).where(
                            Delivery.dose_id == DoseRow.id, Delivery.subscription_id == Subscription.id
                        )
                    ),
                )
            )
            parents = (
                await session.scalars(
                    select(TreatmentRow.id)
                    .where(or_(needs_maintenance, ready))
                    .order_by(TreatmentRow.id)
                    .limit(100)
                    .with_for_update(skip_locked=True)
                )
            ).all()
            if not parents:
                return
            scoped = select(DoseRow.id).where(DoseRow.treatment_id.in_(parents))
            await session.execute(
                update(Delivery)
                .where(
                    Delivery.status.in_(ACTIVE),
                    Delivery.dose_id.in_(scoped),
                    Delivery.dose_id.in_(select(DoseRow.id).where(DoseRow.scheduled_at <= now - OVERDUE_WINDOW)),
                )
                .values(status="expired", lease_token=None, lease_expires_at=None, error="window_expired")
            )
            # Cancel changed regimens and opt-outs, without holding locks during network I/O.
            await session.execute(
                update(Delivery)
                .where(
                    Delivery.status.in_(ACTIVE),
                    Delivery.dose_id.in_(scoped),
                    ~Delivery.dose_id.in_(self._eligible(now)),
                )
                .values(status="cancelled", lease_token=None, lease_expires_at=None, error="no_longer_due")
            )
            await session.execute(
                update(Delivery)
                .where(
                    Delivery.status.in_(ACTIVE),
                    Delivery.attempt_count >= MAX_ATTEMPTS,
                    Delivery.dose_id.in_(scoped),
                    or_(Delivery.lease_expires_at.is_(None), Delivery.lease_expires_at <= now),
                )
                .values(status="failed", lease_token=None, lease_expires_at=None, error="attempt_limit")
            )
            await session.execute(
                update(Delivery)
                .where(
                    Delivery.status == "cancelled",
                    Delivery.dose_id.in_(scoped),
                    Delivery.dose_id.in_(self._eligible(now)),
                    Delivery.attempt_count < MAX_ATTEMPTS,
                )
                .values(status="retry", next_attempt_at=now)
            )
            pairs = (
                await session.execute(
                    select(DoseRow.id, DoseRow.user_id, Subscription.id.label("subscription_id"))
                    .join(TreatmentRow, TreatmentRow.id == DoseRow.treatment_id)
                    .join(Preference, Preference.user_id == DoseRow.user_id)
                    .join(Subscription, Subscription.user_id == DoseRow.user_id)
                    .where(
                        TreatmentRow.id.in_(parents),
                        Preference.enabled.is_(True),
                        due_conditions(now),
                        subscription_session_active(now),
                        ~exists(
                            select(Delivery.id).where(
                                Delivery.dose_id == DoseRow.id, Delivery.subscription_id == Subscription.id
                            )
                        ),
                    )
                    .order_by(DoseRow.scheduled_at, Subscription.id)
                    .limit(500)
                )
            ).all()
            if pairs:
                await session.execute(
                    insert(Delivery)
                    .values(
                        [
                            dict(
                                id=str(uuid4()),
                                user_id=row.user_id,
                                dose_id=row.id,
                                subscription_id=row.subscription_id,
                                status="queued",
                                attempt_count=0,
                                next_attempt_at=now,
                            )
                            for row in pairs
                        ]
                    )
                    .on_conflict_do_nothing(index_elements=["dose_id", "subscription_id"])
                )
                await session.execute(
                    update(DoseRow)
                    .where(DoseRow.id.in_({row.id for row in pairs}))
                    .values(notification_sent=False, notification_sent_at=None)
                )
            await session.commit()

    def _candidates(self, now):
        return (
            select(Delivery, Subscription, DoseRow.scheduled_at)
            .join(DoseRow, DoseRow.id == Delivery.dose_id)
            .join(TreatmentRow, TreatmentRow.id == DoseRow.treatment_id)
            .join(Preference, Preference.user_id == DoseRow.user_id)
            .join(Subscription, Subscription.id == Delivery.subscription_id)
            .where(
                Delivery.user_id == DoseRow.user_id,
                Subscription.user_id == DoseRow.user_id,
                Preference.enabled.is_(True),
                due_conditions(now),
                subscription_session_active(now),
            )
        )

    async def claim(self, now):
        async with self._sessions() as session:
            row = (
                await session.execute(
                    self._candidates(now)
                    .where(
                        or_(
                            Delivery.status.in_(("queued", "retry", "pending")),
                            and_(
                                Delivery.status == "sending",
                                or_(Delivery.lease_expires_at.is_(None), Delivery.lease_expires_at <= now),
                            ),
                        ),
                        or_(Delivery.next_attempt_at.is_(None), Delivery.next_attempt_at <= now),
                        Delivery.attempt_count < MAX_ATTEMPTS,
                    )
                    .order_by(Delivery.next_attempt_at.asc().nullsfirst(), Delivery.id)
                    .limit(1)
                    .with_for_update(skip_locked=True, of=Delivery)
                )
            ).first()
            if row is None:
                return None
            delivery, subscription, scheduled_at = row
            delivery.status = "sending"
            delivery.attempt_count += 1
            delivery.attempted_at = now
            delivery.lease_token = str(uuid4())
            delivery.lease_expires_at = now + DELIVERY_LEASE
            job = PushJob(
                delivery.id,
                delivery.user_id,
                delivery.dose_id,
                subscription.id,
                subscription.endpoint,
                subscription.p256dh,
                subscription.auth,
                delivery.lease_token,
                delivery.attempt_count,
                scheduled_at + OVERDUE_WINDOW,
            )
            await session.commit()
            return job

    async def is_current(self, job, now):
        async with self._sessions() as session:
            row = (
                await session.execute(
                    self._candidates(now).where(
                        Delivery.id == job.id,
                        Delivery.status == "sending",
                        Delivery.lease_token == job.lease_token,
                        Delivery.lease_expires_at > now,
                        Subscription.endpoint == job.endpoint,
                        Subscription.p256dh == job.p256dh,
                        Subscription.auth == job.auth,
                    )
                )
            ).first()
            return row is not None

    async def finish(self, job: PushJob, result: PushResult, now):
        status, next_attempt = result.status, None
        if status == "retry":
            delay = max(30 * 2 ** (job.attempt_count - 1), result.retry_after_seconds or 0)
            next_attempt = now + timedelta(seconds=min(delay, 900))
            if job.attempt_count >= MAX_ATTEMPTS:
                status = "failed"
            elif next_attempt >= job.expires_at:
                status = "expired"
        async with self._sessions() as session:
            # Same parent-first order as schedule edits; never hold it over the HTTP request.
            parent = await session.scalar(
                select(TreatmentRow.id)
                .join(DoseRow, DoseRow.treatment_id == TreatmentRow.id)
                .where(DoseRow.id == job.dose_id, DoseRow.user_id == job.user_id)
                .with_for_update(of=TreatmentRow)
            )
            if parent is None:
                return False
            updated = await session.execute(
                update(Delivery)
                .where(Delivery.id == job.id, Delivery.status == "sending", Delivery.lease_token == job.lease_token)
                .values(
                    status=status,
                    error=result.error,
                    next_attempt_at=next_attempt,
                    lease_token=None,
                    lease_expires_at=None,
                    sent_at=now if status == "sent" else None,
                )
            )
            if not updated.rowcount:
                return False
            # Acknowledgement is per subscription. This compatibility flag is only an aggregate.
            missing = exists(
                select(Subscription.id).where(
                    Subscription.user_id == job.user_id,
                    ~exists(
                        select(Delivery.id).where(
                            Delivery.dose_id == job.dose_id,
                            Delivery.subscription_id == Subscription.id,
                            Delivery.status == "sent",
                        )
                    ),
                )
            )
            subscribed = exists(select(Subscription.id).where(Subscription.user_id == job.user_id))
            all_sent = and_(subscribed, ~missing)
            await session.execute(
                update(DoseRow)
                .where(DoseRow.id == job.dose_id, DoseRow.user_id == job.user_id)
                .values(notification_sent=all_sent, notification_sent_at=case((all_sent, now), else_=None))
            )
            await session.commit()
        if status == "gone":
            # Separate transaction avoids delivery->subscription / cascade lock inversion.
            async with self._sessions() as session:
                await session.scalar(
                    select(TreatmentRow.id)
                    .join(DoseRow, DoseRow.treatment_id == TreatmentRow.id)
                    .where(DoseRow.id == job.dose_id, DoseRow.user_id == job.user_id)
                    .with_for_update(of=TreatmentRow)
                )
                removed = await session.execute(
                    delete(Subscription).where(
                        Subscription.id == job.subscription_id,
                        Subscription.user_id == job.user_id,
                        Subscription.endpoint == job.endpoint,
                        Subscription.p256dh == job.p256dh,
                        Subscription.auth == job.auth,
                    )
                )
                if not removed.rowcount:
                    # A renewal while HTTP was in flight must not be revoked by the old response.
                    await session.execute(
                        update(Delivery)
                        .where(Delivery.id == job.id, Delivery.status == "gone")
                        .values(
                            status="retry", next_attempt_at=now + timedelta(seconds=30), error="subscription_changed"
                        )
                    )
                await session.commit()
        return True
