from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def treatment_payload(**overrides):
    today = date.today()
    payload = {
        "medicine_name": "Ibuprofeno",
        "nregistro": "70039",
        "dosage_text": "1 comprimido",
        "instructions": "Tomar despues de comer",
        "start_date": today.isoformat(),
        "end_date": today.isoformat(),
        "frequency_type": "specific_times",
        "frequency_value": None,
        "times_per_day": None,
        "specific_times": ["08:00", "16:00"],
        "status": "active",
        "source": "manual",
        "reminder_enabled": True,
        "reminder_minutes_before": 10,
    }
    payload.update(overrides)
    return payload


def create_treatment(**overrides):
    response = client.post("/api/treatments", json=treatment_payload(**overrides))
    assert response.status_code == 201, response.text
    return response.json()


def test_create_treatment_generates_specific_time_doses():
    payload = create_treatment()

    assert payload["treatment"]["medicine_name"] == "Ibuprofeno"
    assert len(payload["doses"]) == 2
    assert payload["doses"][0]["notification_scheduled"] is True


@pytest.mark.parametrize("day", ["2027-03-28", "2027-10-31"])
def test_dst_conflict_is_a_controlled_422_and_does_not_create_a_partial_treatment(day):
    response = client.post(
        "/api/treatments",
        json=treatment_payload(
            medicine_name="Prueba calendario",
            nregistro=None,
            start_date=day,
            end_date=day,
            specific_times=["02:30"],
            timezone="Europe/Madrid",
        ),
    )
    assert response.status_code == 422
    assert "cambio horario" in response.json()["detail"]
    assert client.get("/api/treatments").json() == []


def test_invalid_timezone_patch_and_stale_delete_are_atomic_http_errors():
    created = create_treatment(start_date="2030-01-02", end_date="2030-01-02")
    path = f"/api/treatments/{created['treatment']['id']}"
    response = client.patch(path, json={"timezone": "../invalid", "expected_version": 1})
    assert response.status_code == 422
    assert client.get(path).json() == created["treatment"]
    assert client.patch(path, json={"instructions": "Dato revisado", "expected_version": 1}).status_code == 200
    assert client.delete(f"{path}?expected_version=1").status_code == 409
    assert client.get(path).status_code == 200
    assert client.delete(f"{path}?expected_version=2").status_code == 204


def test_list_get_update_and_delete_treatment():
    created = create_treatment()
    treatment_id = created["treatment"]["id"]

    assert len(client.get("/api/treatments").json()) == 1
    assert client.get(f"/api/treatments/{treatment_id}").json()["id"] == treatment_id

    updated = client.patch(
        f"/api/treatments/{treatment_id}",
        json={"status": "paused", "instructions": "Tomar con agua"},
    )

    assert updated.status_code == 200
    assert updated.json()["treatment"]["status"] == "paused"

    deleted = client.delete(f"/api/treatments/{treatment_id}")

    assert deleted.status_code == 204
    assert client.get(f"/api/treatments/{treatment_id}").status_code == 404


def test_generates_every_hours_doses():
    created = create_treatment(
        frequency_type="every_hours",
        frequency_value=8,
        times_per_day=None,
        specific_times=[],
    )

    assert len(created["doses"]) == 3


def test_every_hours_can_start_at_a_confirmed_time():
    created = create_treatment(
        frequency_type="every_hours",
        frequency_value=8,
        times_per_day=None,
        specific_times=["07:30"],
    )

    madrid = ZoneInfo("Europe/Madrid")
    local_times = [
        datetime.fromisoformat(dose["scheduled_at"]).astimezone(madrid).strftime("%H:%M") for dose in created["doses"]
    ]
    assert local_times == ["07:30", "15:30", "23:30"]


def test_generates_times_per_day_doses():
    created = create_treatment(
        frequency_type="times_per_day",
        frequency_value=None,
        times_per_day=3,
        specific_times=[],
    )

    assert len(created["doses"]) == 3


def test_times_per_day_uses_the_confirmed_daily_hours():
    created = create_treatment(
        frequency_type="times_per_day",
        frequency_value=None,
        times_per_day=2,
        specific_times=["07:15", "19:45"],
    )

    madrid = ZoneInfo("Europe/Madrid")
    local_times = [
        datetime.fromisoformat(dose["scheduled_at"]).astimezone(madrid).strftime("%H:%M") for dose in created["doses"]
    ]
    assert local_times == ["07:15", "19:45"]


def test_list_doses_by_date_and_mark_states():
    created = create_treatment()
    dose_id = created["doses"][0]["id"]
    today = date.today().isoformat()

    daily = client.get("/api/doses", params={"date": today})
    assert daily.status_code == 200
    assert len(daily.json()) == 2

    taken = client.patch(f"/api/doses/{dose_id}/taken")
    assert taken.status_code == 200
    assert taken.json()["status"] == "taken"
    assert taken.json()["taken_at"] is not None

    skipped = client.patch(f"/api/doses/{dose_id}/skipped", json={"notes": "Nauseas"})
    assert skipped.status_code == 200
    assert skipped.json()["status"] == "skipped"
    assert skipped.json()["notes"] == "Nauseas"

    pending = client.patch(f"/api/doses/{dose_id}/pending", json={"notes": "Reprogramar"})
    assert pending.status_code == 200
    assert pending.json()["status"] in ("pending", "missed")
    assert pending.json()["taken_at"] is None


@pytest.mark.parametrize("now", [datetime(2030, 1, 1, 12, tzinfo=UTC), datetime(2030, 1, 1, 23, 30, tzinfo=UTC)])
def test_upcoming_doses_and_due_notifications(now, monkeypatch):
    from app.application.treatments.service import TreatmentApplicationService
    from app.infrastructure.persistence.memory.treatments import InMemoryTreatmentUnitOfWork, memory_treatment_store
    from app.repositories.registry import get_treatment_service

    service = TreatmentApplicationService(
        lambda: InMemoryTreatmentUnitOfWork(memory_treatment_store), clock=lambda: now
    )
    monkeypatch.setitem(app.dependency_overrides, get_treatment_service, lambda: service)
    local_now = now.astimezone(ZoneInfo("Europe/Madrid"))
    today = local_now.date().isoformat()
    tomorrow = (local_now.date() + timedelta(days=1)).isoformat()
    created = create_treatment(start_date=tomorrow, end_date=tomorrow, specific_times=["08:00"])

    upcoming = client.get("/api/doses/upcoming")
    assert upcoming.status_code == 200
    assert upcoming.json()[0]["id"] == created["doses"][0]["id"]

    create_treatment(start_date=today, end_date=today, specific_times=[local_now.strftime("%H:%M")])
    prefs = client.patch(
        "/api/notifications/preferences",
        json={"enabled": True, "reminder_minutes_before": 0, "polling_interval_seconds": 60},
    )
    assert prefs.status_code == 200
    assert prefs.json()["enabled"] is True

    due = client.get("/api/notifications/due")
    assert due.status_code == 200
    assert due.json()

    dose_id = due.json()[0]["id"]
    sent = client.patch(f"/api/notifications/{dose_id}/sent")
    assert sent.status_code == 200
    assert sent.json()["notification_sent"] is True


def test_skipping_the_next_dose_advances_today_to_the_following_one():
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    created = create_treatment(
        start_date=tomorrow,
        end_date=tomorrow,
        specific_times=["08:00", "16:00"],
    )
    first, second = created["doses"]

    skipped = client.patch(f"/api/doses/{first['id']}/skipped", json={})
    assert skipped.status_code == 200

    today = client.get("/api/today", params={"date": tomorrow})
    assert today.status_code == 200
    assert today.json()["next_dose"]["id"] == second["id"]


def test_editing_treatment_preserves_marked_history():
    tomorrow = date.today() + timedelta(days=1)
    day_after = tomorrow + timedelta(days=1)
    created = create_treatment(
        start_date=tomorrow.isoformat(),
        end_date=day_after.isoformat(),
        specific_times=["08:00"],
    )
    dose_id = created["doses"][0]["id"]
    client.patch(f"/api/doses/{dose_id}/taken")

    patched = client.patch(
        f"/api/treatments/{created['treatment']['id']}",
        json={"specific_times": ["09:00", "21:00"]},
    )

    assert patched.status_code == 200
    doses = patched.json()["doses"]
    assert any(dose["id"] == dose_id and dose["status"] == "taken" for dose in doses)
    madrid = ZoneInfo("Europe/Madrid")
    assert any(datetime.fromisoformat(dose["scheduled_at"]).astimezone(madrid).hour == 21 for dose in doses)
