from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def _payload(**overrides):
    tomorrow = date.today() + timedelta(days=1)
    value = {
        "medicine_name": "Paracetamol",
        "nregistro": "12345",
        "dosage_text": "1 comprimido",
        "instructions": "Seguir la pauta confirmada",
        "start_date": tomorrow.isoformat(),
        "end_date": tomorrow.isoformat(),
        "frequency_type": "specific_times",
        "frequency_value": None,
        "times_per_day": None,
        "specific_times": ["08:00", "20:00"],
        "status": "active",
        "source": "manual",
        "reminder_enabled": True,
        "reminder_minutes_before": 10,
        "timezone": "Europe/Madrid",
    }
    value.update(overrides)
    return value


def test_treatment_and_dose_http_contract_is_stable():
    created = client.post("/api/treatments", json=_payload())

    assert created.status_code == 201
    body = created.json()
    assert set(body) == {"treatment", "doses"}
    assert set(body["treatment"]) == {
        "medicine_name",
        "nregistro",
        "dosage_text",
        "instructions",
        "start_date",
        "end_date",
        "frequency_type",
        "frequency_value",
        "times_per_day",
        "specific_times",
        "status",
        "source",
        "reminder_enabled",
        "reminder_minutes_before",
        "timezone",
        "id",
        "version",
        "created_at",
        "updated_at",
    }
    assert len(body["doses"]) == 2
    assert set(body["doses"][0]) == {
        "id",
        "treatment_id",
        "medicine_name",
        "dosage_text",
        "instructions",
        "scheduled_at",
        "status",
        "taken_at",
        "notes",
        "notification_scheduled",
        "notification_sent",
        "notification_sent_at",
        "version",
        "created_at",
        "updated_at",
    }


def test_marked_dose_history_survives_a_schedule_edit():
    created = client.post("/api/treatments", json=_payload()).json()
    treatment_id = created["treatment"]["id"]
    marked_id = created["doses"][0]["id"]
    marked = client.patch(f"/api/doses/{marked_id}/taken")

    assert marked.status_code == 200
    updated = client.patch(
        f"/api/treatments/{treatment_id}",
        json={"specific_times": ["09:00", "21:00"]},
    )

    assert updated.status_code == 200
    doses = updated.json()["doses"]
    assert any(item["id"] == marked_id and item["status"] == "taken" for item in doses)
