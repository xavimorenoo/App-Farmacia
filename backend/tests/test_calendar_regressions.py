from datetime import UTC, date, datetime, timedelta
from itertools import count
from zoneinfo import ZoneInfo

import pytest

from app.application.treatments.service import TreatmentApplicationService, TreatmentInput, TreatmentValidationError
from app.domain.treatments.entities import DoseStatus, FrequencyType, TreatmentSource, TreatmentStatus
from app.infrastructure.persistence.memory.treatments import InMemoryTreatmentUnitOfWork, MemoryTreatmentStore


def payload(**changes):
    values = dict(
        medicine_name="Prueba de calendario",
        nregistro=None,
        dosage_text="Dato ficticio",
        instructions=None,
        start_date=date(2030, 1, 2),
        end_date=date(2030, 1, 3),
        frequency_type=FrequencyType.specific_times,
        frequency_value=None,
        times_per_day=None,
        specific_times=["08:00", "20:00"],
        status=TreatmentStatus.active,
        source=TreatmentSource.manual,
        reminder_enabled=True,
        reminder_minutes_before=10,
        timezone="Europe/Madrid",
    )
    values.update(changes)
    return TreatmentInput(**values)


def setup_service(now=datetime(2030, 1, 1, tzinfo=UTC)):
    store = MemoryTreatmentStore()
    ids = count()
    clock = [now]
    service = TreatmentApplicationService(
        lambda: InMemoryTreatmentUnitOfWork(store), clock=lambda: clock[0], id_factory=lambda: f"test-{next(ids)}"
    )
    return store, service, clock


@pytest.mark.asyncio
@pytest.mark.parametrize("day", [date(2026, 3, 28), date(2026, 10, 24)])
async def test_hourly_intervals_are_real_elapsed_hours_across_dst(day):
    _, service, _ = setup_service(datetime(2026, 1, 1, tzinfo=UTC))
    created = await service.create_treatment(
        payload(
            start_date=day,
            end_date=day + timedelta(days=2),
            frequency_type=FrequencyType.every_hours,
            frequency_value=8,
            specific_times=["08:00"],
        ),
        "user",
    )
    times = [dose.scheduled_at for dose in created.doses]
    assert all(right - left == timedelta(hours=8) for left, right in zip(times, times[1:]))
    assert len(times) == len(set(times))


@pytest.mark.asyncio
@pytest.mark.parametrize("day", [date(2026, 3, 29), date(2026, 10, 25)])
async def test_nonexistent_or_ambiguous_fixed_times_require_manual_review(day):
    store, service, _ = setup_service(datetime(2026, 1, 1, tzinfo=UTC))
    with pytest.raises(TreatmentValidationError):
        await service.create_treatment(payload(start_date=day, end_date=day, specific_times=["02:30"]), "user")
    assert not store.treatments and not store.doses


@pytest.mark.asyncio
async def test_pausing_removes_future_pending_but_preserves_marked_history():
    store, service, _ = setup_service()
    created = await service.create_treatment(payload(), "user")
    taken, skipped = created.doses[:2]
    await service.mark_dose(taken.id, "taken", "user", notes=None, expected_version=1, idempotency_key="taken")
    await service.mark_dose(
        skipped.id, "skipped", "user", notes="Nota ficticia", expected_version=1, idempotency_key="skipped"
    )
    history = {dose.id: dose for dose in store.doses.values() if dose.status != DoseStatus.pending}
    paused = await service.update_treatment(created.treatment.id, {"status": TreatmentStatus.paused}, "user", 1)
    assert not [dose for dose in paused.doses if dose.status == DoseStatus.pending]
    assert {dose.id: dose for dose in store.doses.values()} == history
    assert await service.list_upcoming_doses("user") == []


@pytest.mark.asyncio
async def test_changing_instructions_does_not_replace_pending_dose_ids():
    store, service, _ = setup_service()
    created = await service.create_treatment(payload(), "user")
    updated = await service.update_treatment(created.treatment.id, {"instructions": "Dato revisado"}, "user", 1)
    assert {dose.id for dose in updated.doses} == {dose.id for dose in created.doses}
    assert all(dose.instructions == "Dato revisado" for dose in updated.doses)
    assert all(dose.version == 2 for dose in store.doses.values())


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [TreatmentStatus.paused, TreatmentStatus.completed, TreatmentStatus.cancelled])
async def test_initial_inactive_treatments_do_not_schedule_new_doses(status):
    _, service, _ = setup_service()
    created = await service.create_treatment(payload(status=status), "user")
    assert created.doses == []


@pytest.mark.asyncio
async def test_noncanonical_duplicate_clock_times_are_rejected():
    _, service, _ = setup_service()
    with pytest.raises(TreatmentValidationError):
        await service.create_treatment(payload(specific_times=["08:00", "8:00"]), "user")


@pytest.mark.asyncio
async def test_paused_treatment_has_no_due_reminders_for_unmarked_past_doses():
    _, service, clock = setup_service()
    created = await service.create_treatment(payload(), "user")
    clock[0] = datetime(2030, 1, 3, 12, tzinfo=UTC)
    await service.update_notification_preferences({"enabled": True}, "user", "Europe/Madrid")
    await service.update_treatment(created.treatment.id, {"status": TreatmentStatus.paused}, "user", 1)
    assert await service.list_due_notifications("user", "Europe/Madrid") == []


@pytest.mark.asyncio
@pytest.mark.parametrize("day", [date(2026, 3, 28), date(2026, 10, 24)])
async def test_fixed_times_remain_fixed_in_the_treatment_timezone(day):
    _, service, _ = setup_service(datetime(2026, 1, 1, tzinfo=UTC))
    created = await service.create_treatment(payload(start_date=day, end_date=day + timedelta(days=2)), "user")
    assert [dose.scheduled_at.astimezone(ZoneInfo("Europe/Madrid")).strftime("%H:%M") for dose in created.doses] == [
        "08:00",
        "20:00",
    ] * 3


@pytest.mark.asyncio
@pytest.mark.parametrize("day,hours", [(date(2026, 3, 29), 23), (date(2026, 10, 25), 25)])
async def test_daily_bounds_use_local_midnight_even_on_dst_days(day, hours):
    _, service, _ = setup_service(datetime(2026, 1, 1, tzinfo=UTC))
    created = await service.create_treatment(
        payload(start_date=day, end_date=day + timedelta(days=1), specific_times=["00:00", "23:59"]), "user"
    )
    doses = await service.list_doses_by_date(day, "user", "Europe/Madrid")
    assert [dose.id for dose in doses] == [dose.id for dose in created.doses[:2]]
    start, end = service._utc_date_bounds(day, "Europe/Madrid")
    assert end - start == timedelta(hours=hours)


@pytest.mark.asyncio
async def test_timezone_edit_preserves_confirmed_history_and_retained_instants():
    store, service, _ = setup_service()
    created = await service.create_treatment(payload(), "user")
    first = await service.mark_dose(
        created.doses[0].id, "taken", "user", notes="Confirmado", expected_version=1, idempotency_key=None
    )
    updated = await service.update_treatment(created.treatment.id, {"timezone": "Atlantic/Canary"}, "user", 1)
    assert store.doses[first.id] == first
    pending = [dose for dose in updated.doses if dose.status == DoseStatus.pending]
    assert all(
        dose.scheduled_at.astimezone(ZoneInfo("Atlantic/Canary")).strftime("%H:%M") in ["08:00", "20:00"]
        for dose in pending
    )
    assert len({dose.scheduled_at for dose in updated.doses}) == len(updated.doses)


@pytest.mark.asyncio
async def test_schedule_edit_retains_ids_at_unchanged_instants_and_marked_history():
    store, service, _ = setup_service()
    created = await service.create_treatment(payload(), "user")
    skipped = await service.mark_dose(
        created.doses[1].id, "skipped", "user", notes="Confirmado", expected_version=1, idempotency_key=None
    )
    updated = await service.update_treatment(created.treatment.id, {"specific_times": ["08:00", "21:00"]}, "user", 1)
    assert store.doses[skipped.id] == skipped
    assert {created.doses[0].id, created.doses[2].id}.issubset(dose.id for dose in updated.doses)
    assert created.doses[3].id not in store.doses


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [TreatmentStatus.paused, TreatmentStatus.completed, TreatmentStatus.cancelled])
async def test_resume_generates_only_future_doses_and_keeps_overdue_history(status):
    store, service, clock = setup_service()
    created = await service.create_treatment(payload(), "user")
    clock[0] = datetime(2030, 1, 2, 12, tzinfo=UTC)
    await service.update_treatment(created.treatment.id, {"status": status}, "user", 1)
    missed_id = created.doses[0].id
    assert store.doses[missed_id].status == DoseStatus.pending
    resumed = await service.update_treatment(created.treatment.id, {"status": TreatmentStatus.active}, "user", 2)
    assert len(resumed.doses) == 4
    assert next(dose for dose in resumed.doses if dose.id == missed_id).status == DoseStatus.missed
    assert all(dose.scheduled_at >= clock[0] for dose in resumed.doses if dose.id != missed_id)


@pytest.mark.asyncio
async def test_noop_update_does_not_invalidate_dose_versions():
    _, service, _ = setup_service()
    created = await service.create_treatment(payload(), "user")
    updated = await service.update_treatment(created.treatment.id, {}, "user", 1)
    assert updated.doses == created.doses


@pytest.mark.asyncio
async def test_past_due_projection_does_not_mutate_storage_and_is_user_scoped():
    store, service, clock = setup_service()
    created = await service.create_treatment(payload(specific_times=["00:00"]), "user")
    clock[0] = datetime(2030, 1, 2, tzinfo=UTC)
    today = await service.get_today(date(2030, 1, 2), "user", "Europe/Madrid")
    assert today.doses[0].status == DoseStatus.missed
    assert today.next_dose.id == created.doses[1].id
    assert store.doses[created.doses[0].id].status == DoseStatus.pending
    assert await service.list_doses_by_date(date(2030, 1, 2), "other", "Europe/Madrid") == []


@pytest.mark.asyncio
async def test_excessive_plan_is_rejected_atomically_instead_of_truncated():
    store, service, _ = setup_service()
    with pytest.raises(TreatmentValidationError, match="10000"):
        await service.create_treatment(payload(end_date=date(2099, 1, 1)), "user")
    assert not store.treatments and not store.doses


@pytest.mark.asyncio
async def test_reactivation_checks_future_fixed_dates_not_old_dst_gaps():
    _, service, _ = setup_service(datetime(2026, 10, 16, tzinfo=UTC))
    created = await service.create_treatment(
        payload(
            start_date=date(2026, 3, 28),
            end_date=date(2026, 10, 17),
            specific_times=["02:30"],
            status=TreatmentStatus.paused,
        ),
        "user",
    )
    active = await service.update_treatment(created.treatment.id, {"status": TreatmentStatus.active}, "user", 1)
    assert len(active.doses) == 2
