from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.api import auth as auth_api
from app.main import app


client = TestClient(app)


def _register(email: str) -> tuple[str, dict, str]:
    response = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "display_name": email.split("@", 1)[0].title(),
            "password": "Clave-segura-123",
            "timezone": "Europe/Madrid",
        },
    )
    assert response.status_code == 201, response.text
    return (
        response.json()["access_token"],
        response.json(),
        response.cookies.get("app_medica_refresh"),
    )


def _treatment_payload() -> dict:
    tomorrow = date.today() + timedelta(days=1)
    return {
        "medicine_name": "Medicamento confirmado",
        "dosage_text": "1 comprimido",
        "start_date": tomorrow.isoformat(),
        "end_date": tomorrow.isoformat(),
        "frequency_type": "specific_times",
        "specific_times": ["09:00"],
        "timezone": "Europe/Madrid",
    }


def test_refresh_rotation_logout_and_recovery_code_are_single_use():
    email = "xavier@example.com"
    token, payload, original_refresh = _register(email)
    headers = {"Authorization": f"Bearer {token}"}

    refreshed = client.post("/api/auth/refresh")
    assert refreshed.status_code == 200

    replay_client = TestClient(app)
    replay_client.cookies.set("app_medica_refresh", original_refresh)
    replay = replay_client.post("/api/auth/refresh")
    assert replay.status_code == 401

    current_refresh = refreshed.cookies.get("app_medica_refresh")
    logout = client.post("/api/auth/logout", headers=headers)
    assert logout.status_code == 200
    revoked_client = TestClient(app)
    revoked_client.cookies.set("app_medica_refresh", current_refresh)
    assert revoked_client.post("/api/auth/refresh").status_code == 401

    recovery_code = payload["recovery_codes"][0]
    recovery = client.post(
        "/api/auth/recover",
        json={
            "email": email,
            "recovery_code": recovery_code,
            "new_password": "Nueva-clave-456",
        },
    )
    assert recovery.status_code == 200
    assert (
        client.post(
            "/api/auth/recover",
            json={
                "email": email,
                "recovery_code": recovery_code,
                "new_password": "Otra-clave-789",
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/auth/login",
            json={"email": email, "password": "Nueva-clave-456"},
        ).status_code
        == 200
    )


def test_email_is_normalized_and_used_for_login():
    token, payload, _ = _register("XaviLlito5@Gmail.com")

    assert token
    assert payload["user"]["email"] == "xavillito5@gmail.com"
    login = client.post(
        "/api/auth/login",
        json={"email": "XAVILLITO5@GMAIL.COM", "password": "Clave-segura-123"},
    )
    assert login.status_code == 200


def test_password_reset_code_is_emailed_and_single_use(monkeypatch):
    email = "recuperacion@example.com"
    _register(email)
    delivered = {}

    async def fake_send(target_email: str, display_name: str, code: str) -> None:
        delivered.update(email=target_email, display_name=display_name, code=code)

    monkeypatch.setattr(auth_api, "email_delivery_configured", lambda: True)
    monkeypatch.setattr(auth_api, "send_password_reset_email", fake_send)

    requested = client.post("/api/auth/password-reset/request", json={"email": email})
    assert requested.status_code == 202
    assert delivered["email"] == email
    assert len(delivered["code"]) == 6

    confirmed = client.post(
        "/api/auth/password-reset/confirm",
        json={
            "email": email,
            "code": delivered["code"],
            "new_password": "Nueva-email-456",
        },
    )
    assert confirmed.status_code == 200
    assert (
        client.post(
            "/api/auth/login",
            json={"email": email, "password": "Nueva-email-456"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/auth/password-reset/confirm",
            json={
                "email": email,
                "code": delivered["code"],
                "new_password": "Otra-email-789",
            },
        ).status_code
        == 422
    )


def test_medical_data_is_isolated_between_users():
    alice_token, _, _ = _register("alice@example.com")
    bob_token, _, _ = _register("bob@example.com")
    alice_headers = {"Authorization": f"Bearer {alice_token}"}
    bob_headers = {"Authorization": f"Bearer {bob_token}"}

    created = client.post(
        "/api/treatments",
        json=_treatment_payload(),
        headers=alice_headers,
    )
    assert created.status_code == 201, created.text
    treatment_id = created.json()["treatment"]["id"]

    assert len(client.get("/api/treatments", headers=alice_headers).json()) == 1
    assert client.get("/api/treatments", headers=bob_headers).json() == []
    assert client.get(f"/api/treatments/{treatment_id}", headers=bob_headers).status_code == 404
    assert client.get("/api/doses", params={"date": date.today()}, headers=bob_headers).json() == []


def test_stale_versions_return_conflict():
    token, _, _ = _register("version-user@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post(
        "/api/treatments",
        json=_treatment_payload(),
        headers=headers,
    ).json()
    treatment = created["treatment"]
    dose = created["doses"][0]

    taken = client.patch(
        f"/api/doses/{dose['id']}/taken",
        json={"expected_version": dose["version"]},
        headers=headers,
    )
    assert taken.status_code == 200
    assert (
        client.patch(
            f"/api/doses/{dose['id']}/skipped",
            json={"expected_version": dose["version"]},
            headers=headers,
        ).status_code
        == 409
    )

    first_patch = client.patch(
        f"/api/treatments/{treatment['id']}",
        json={"instructions": "Con agua", "expected_version": treatment["version"]},
        headers=headers,
    )
    assert first_patch.status_code == 200
    assert (
        client.patch(
            f"/api/treatments/{treatment['id']}",
            json={"instructions": "Dato obsoleto", "expected_version": treatment["version"]},
            headers=headers,
        ).status_code
        == 409
    )
