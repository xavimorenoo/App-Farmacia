from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_privacy_defaults_and_deletion_request_are_safe_and_idempotent():
    preferences = client.get("/api/privacy/preferences")
    assert preferences.status_code == 200
    assert preferences.json()["retain_prescription_originals"] is False
    assert preferences.json()["retain_chat_history"] is False

    assert client.get("/api/privacy/deletion-request").status_code == 204
    first = client.post("/api/privacy/deletion-request")
    second = client.post("/api/privacy/deletion-request")

    assert first.status_code == 201
    assert first.json()["status"] == "pending"
    assert second.json()["id"] == first.json()["id"]
