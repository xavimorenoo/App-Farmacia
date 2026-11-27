from datetime import UTC, date, datetime

import pytest
from pydantic import ValidationError

from app.application.treatments.service import TreatmentValidationError
from app.schemas.push import PushSubscriptionCreate
from test_calendar_regressions import payload, setup_service


@pytest.mark.asyncio
async def test_due_uses_the_confirmed_treatment_lead_time():
    _, service, _ = setup_service(datetime(2030, 1, 1, 12, tzinfo=UTC))
    await service.create_treatment(
        payload(
            start_date=date(2030, 1, 1), end_date=date(2030, 1, 1), specific_times=["13:15"], reminder_minutes_before=30
        ),
        "user",
    )
    await service.update_notification_preferences(
        {"enabled": True, "reminder_minutes_before": 0}, "user", "Europe/Madrid"
    )
    assert len(await service.list_due_notifications("user", "Europe/Madrid")) == 1


@pytest.mark.asyncio
async def test_due_does_not_replay_reminders_older_than_thirty_minutes():
    _, service, _ = setup_service(datetime(2030, 1, 1, 12, tzinfo=UTC))
    await service.create_treatment(
        payload(start_date=date(2030, 1, 1), end_date=date(2030, 1, 1), specific_times=["12:00"]), "user"
    )
    await service.update_notification_preferences({"enabled": True}, "user", "Europe/Madrid")
    assert await service.list_due_notifications("user", "Europe/Madrid") == []


@pytest.mark.asyncio
async def test_a_local_ack_does_not_mark_all_devices_or_change_dose_version():
    store, service, _ = setup_service(datetime(2030, 1, 1, 12, tzinfo=UTC))
    created = await service.create_treatment(
        payload(start_date=date(2030, 1, 1), end_date=date(2030, 1, 1), specific_times=["13:00"]), "user"
    )
    await service.update_notification_preferences({"enabled": True}, "user", "Europe/Madrid")
    await service.mark_notification_sent(created.doses[0].id, "user")
    saved = store.doses[created.doses[0].id]
    assert not saved.notification_sent and saved.version == 1


@pytest.mark.asyncio
async def test_null_notification_preferences_are_rejected_before_saving():
    _, service, _ = setup_service()
    with pytest.raises(TreatmentValidationError):
        await service.update_notification_preferences({"enabled": None}, "user", "Europe/Madrid")


def test_push_endpoint_cannot_target_the_internal_network():
    with pytest.raises(ValidationError):
        PushSubscriptionCreate(endpoint="http://127.0.0.1:8001/api/health", keys={"p256dh": "a" * 87, "auth": "a" * 22})


@pytest.mark.asyncio
async def test_public_key_alone_does_not_claim_the_worker_is_configured(monkeypatch):
    from types import SimpleNamespace
    from app.api import push

    monkeypatch.setattr(
        push, "get_settings", lambda: SimpleNamespace(vapid_public_key="synthetic", vapid_private_key="")
    )
    response = await push.vapid_public_key(_user=None)
    assert not response.available and response.public_key is None
