from dataclasses import replace
from datetime import UTC, datetime, timedelta
import logging
from types import SimpleNamespace

import jwt
import pytest

from fastapi.testclient import TestClient

from app.main import app
from app.repositories.registry import memory_auth_repository
from app.api import auth as auth_api
from app.api import dependencies
from app.core.config import get_settings
from app.core.security import decode_token, hash_secret
from test_auth_and_isolation import _treatment_payload


PASSWORD = "Clave-sintetica-123"


@pytest.mark.parametrize(
    "configuration",
    [{"database_url": "postgresql://not-used"}, {"allow_in_memory_repository": False}],
)
def test_legacy_test_identity_requires_an_isolated_memory_repository(monkeypatch, configuration):
    settings = replace(get_settings(), **configuration)
    monkeypatch.setattr(dependencies, "get_settings", lambda: settings)
    assert TestClient(app).get("/api/auth/me").status_code == 401


@pytest.fixture
def frozen_throttle_clock(monkeypatch):
    from app.api import auth_throttle

    monkeypatch.setattr(auth_throttle, "time", SimpleNamespace(time=lambda: 1_800_000_000))


def register(client, email="security@example.com"):
    response = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "display_name": "Prueba sintetica",
            "password": PASSWORD,
        },
    )
    assert response.status_code == 201, response.text
    return response.json(), {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_logout_revokes_access_without_revoking_another_device():
    first, second = TestClient(app), TestClient(app)
    _, headers = register(first)
    login = second.post("/api/auth/login", json={"email": "security@example.com", "password": PASSWORD}).json()
    other = {"Authorization": f"Bearer {login['access_token']}"}
    assert first.post("/api/auth/logout", headers=headers).status_code == 200
    assert first.get("/api/auth/me", headers=headers).status_code == 401
    assert second.get("/api/auth/me", headers=other).status_code == 200


def test_recovery_revokes_existing_access_tokens():
    client = TestClient(app)
    payload, headers = register(client)
    response = client.post(
        "/api/auth/recover",
        json={
            "email": payload["user"]["email"],
            "recovery_code": payload["recovery_codes"][0],
            "new_password": "Nueva-sintetica-456",
        },
    )
    assert response.status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_admin_cannot_choose_another_accounts_password():
    client = TestClient(app)
    admin, headers = register(client, "admin@example.com")
    user = memory_auth_repository.users[admin["user"]["id"]]
    memory_auth_repository.users[user.id] = replace(user, role="admin")
    target, _ = register(TestClient(app), "target@example.com")
    response = client.post(
        f"/api/auth/admin/users/{target['user']['id']}/reset",
        json={"new_password": "Elegida-por-admin-123"},
        headers=headers,
    )
    assert response.status_code == 422
    assert (
        client.post(
            "/api/auth/login", json={"email": "target@example.com", "password": "Elegida-por-admin-123"}
        ).status_code
        == 401
    )


def test_delete_account_requires_password_and_deletes_only_owner():
    client, other = TestClient(app), TestClient(app)
    _, headers = register(client)
    _, other_headers = register(other, "other@example.com")
    for browser, auth in [(client, headers), (other, other_headers)]:
        assert browser.post("/api/treatments", json=_treatment_payload(), headers=auth).status_code == 201
    wrong = client.request(
        "DELETE", "/api/privacy/account", json={"password": "incorrecta", "confirmation": "ELIMINAR"}, headers=headers
    )
    assert wrong.status_code == 401
    deleted = client.request(
        "DELETE", "/api/privacy/account", json={"password": PASSWORD, "confirmation": "ELIMINAR"}, headers=headers
    )
    assert deleted.status_code == 204
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    assert len(other.get("/api/treatments", headers=other_headers).json()) == 1
    assert (
        client.post("/api/auth/login", json={"email": "security@example.com", "password": PASSWORD}).status_code == 401
    )


def test_cross_origin_cookie_refresh_is_rejected():
    client = TestClient(app)
    register(client)
    assert client.post("/api/auth/refresh", headers={"Origin": "https://untrusted.example"}).status_code == 403


def test_recovery_codes_require_password_reauthentication():
    client = TestClient(app)
    _, headers = register(client)
    assert client.post("/api/auth/recovery-codes", headers=headers).status_code == 422
    assert client.post("/api/auth/recovery-codes", json={"password": "incorrecta"}, headers=headers).status_code == 401


def test_logout_without_access_header_revokes_cookie_session_and_is_idempotent():
    client = TestClient(app)
    _, headers = register(client)
    assert client.post("/api/auth/logout").status_code == 200
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_logout_with_bearer_only_revokes_that_session():
    client = TestClient(app)
    _, headers = register(client)
    client.cookies.clear()
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_refresh_has_fixed_expiry_session_id_and_cookie_flags():
    client = TestClient(app)
    payload, headers = register(client)
    first = decode_token(client.cookies.get("app_medica_refresh"), "refresh")
    response = client.post("/api/auth/refresh")
    current = decode_token(response.cookies.get("app_medica_refresh"), "refresh")
    assert first["sid"] == current["sid"] and first["jti"] != current["jti"]
    assert first["exp"] == current["exp"]
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api/auth" in cookie
    claims = decode_token(payload["access_token"], "access")
    assert "email" not in claims and "role" not in claims
    assert len(memory_auth_repository.sessions) == 1


@pytest.mark.parametrize("changes", [dict(exp=1), dict(type="refresh"), dict(sid="not-a-session")])
def test_invalid_access_claims_are_rejected(changes):
    client = TestClient(app)
    payload, _ = register(client)
    claims = decode_token(payload["access_token"], "access") | changes
    forged = jwt.encode(claims, get_settings().jwt_secret, algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_jwt_without_expiry_and_legacy_stateless_access_are_rejected():
    client = TestClient(app)
    payload, _ = register(client)
    claims = decode_token(payload["access_token"], "access")
    for missing in ("exp", "sid"):
        candidate = {key: value for key, value in claims.items() if key != missing}
        token = jwt.encode(candidate, get_settings().jwt_secret, algorithm="HS256")
        assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_expired_or_disabled_session_rejects_access_and_refresh():
    client = TestClient(app)
    payload, headers = register(client)
    refresh = decode_token(client.cookies.get("app_medica_refresh"), "refresh")
    key = hash_secret(refresh["jti"])
    memory_auth_repository.sessions[key] = (payload["user"]["id"], datetime.now(UTC) - timedelta(seconds=1), False)
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    assert client.post("/api/auth/refresh").status_code == 401


def test_admin_sends_reset_to_owner_without_disclosing_code(monkeypatch):
    client = TestClient(app)
    admin, headers = register(client, "admin@example.com")
    owner = memory_auth_repository.users[admin["user"]["id"]]
    memory_auth_repository.users[owner.id] = replace(owner, role="admin")
    target, target_headers = register(TestClient(app), "target@example.com")
    sent = []

    async def deliver(email, name, code):
        sent.append((email, code))

    monkeypatch.setattr(auth_api, "email_delivery_configured", lambda: True)
    monkeypatch.setattr(auth_api, "send_password_reset_email", deliver)
    result = client.post(
        f"/api/auth/admin/users/{target['user']['id']}/reset", headers=headers, json={"password": PASSWORD}
    )
    assert result.status_code == 200 and len(sent) == 1
    assert sent[0][0] == "target@example.com" and sent[0][1] not in result.text
    # Merely requesting recovery neither replaces the password nor revokes the owner.
    assert client.get("/api/auth/me", headers=target_headers).status_code == 200
    assert client.get("/api/treatments", headers=headers).json() == []
    assert (
        client.post(
            f"/api/auth/admin/users/{owner.id}/reset", headers=target_headers, json={"password": PASSWORD}
        ).status_code
        == 403
    )


def test_email_failure_logs_neither_recipient_nor_exception_payload(monkeypatch, caplog):
    client = TestClient(app)
    register(client)

    async def fail(*args):
        raise auth_api.EmailDeliveryError("recipient-private@example.com secret-code private-smtp")

    monkeypatch.setattr(auth_api, "email_delivery_configured", lambda: True)
    monkeypatch.setattr(auth_api, "send_password_reset_email", fail)
    with caplog.at_level(logging.WARNING):
        result = client.post("/api/auth/password-reset/request", json={"email": "security@example.com"})
    assert result.status_code == 202
    assert "password_reset_delivery_failed" in caplog.text
    assert (
        "recipient-private" not in caplog.text
        and "secret-code" not in caplog.text
        and "private-smtp" not in caplog.text
    )


def test_validation_does_not_echo_password_and_registration_cannot_set_role():
    client = TestClient(app)
    response = client.post("/api/auth/register", json={"email": "bad", "display_name": "Test", "password": "secret"})
    assert response.status_code == 422 and "secret" not in response.text
    response = client.post(
        "/api/auth/register",
        json={
            "email": "test@example.com",
            "display_name": "Test",
            "password": PASSWORD,
            "role": "admin",
            "user_id": "foreign",
        },
    )
    assert response.status_code == 422


def test_rate_limit_cannot_be_bypassed_by_forwarded_header(frozen_throttle_clock):
    client = TestClient(app)
    for index in range(12):
        result = client.post(
            "/api/auth/login",
            json={"email": f"unknown{index}@example.com", "password": PASSWORD},
            headers={"X-Forwarded-For": f"192.0.2.{index}"},
        )
        assert result.status_code == 401
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "unknown@example.com", "password": PASSWORD},
            headers={"X-Forwarded-For": "192.0.2.99"},
        ).status_code
        == 429
    )


def test_recovery_budget_is_per_account_even_from_different_ips(frozen_throttle_clock):
    for index in range(6):
        client = TestClient(app, client=(f"192.0.2.{index}", 1234))
        result = client.post(
            "/api/auth/recover",
            json={"email": "target@example.com", "recovery_code": "invalid", "new_password": PASSWORD},
        )
        assert result.status_code == (422 if index < 5 else 429), result.text


def test_email_normalization_cannot_bypass_the_account_budget(frozen_throttle_clock):
    for index in range(6):
        email = "target@example.com" if index == 0 else f"Synthetic Name {index} <target@example.com>"
        client = TestClient(app, client=(f"192.0.2.{index}", 1234))
        result = client.post(
            "/api/auth/recover", json={"email": email, "recovery_code": "invalid", "new_password": PASSWORD}
        )
        assert result.status_code == (422 if index < 5 else 429), result.text


@pytest.mark.parametrize(
    "path",
    [
        "/api/auth/me",
        "/api/treatments",
        "/api/doses",
        "/api/today",
        "/api/notifications/preferences",
        "/api/privacy/preferences",
        "/api/push/vapid-public-key",
        "/api/medicamentos/buscar?nombre=test",
    ],
)
def test_no_anonymous_test_bypass_outside_test_environment(monkeypatch, path):
    from app.api import dependencies

    monkeypatch.setattr(dependencies, "get_settings", lambda: replace(get_settings(), app_env="production"))
    assert TestClient(app).get(path).status_code == 401


def test_recovery_rotation_invalidates_old_codes_and_preserves_only_new_codes():
    client = TestClient(app)
    payload, headers = register(client)
    response = client.post("/api/auth/recovery-codes", json={"password": PASSWORD}, headers=headers)
    assert response.status_code == 200
    assert (
        client.post(
            "/api/auth/recover",
            json={
                "email": "security@example.com",
                "recovery_code": payload["recovery_codes"][0],
                "new_password": PASSWORD,
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/auth/recover",
            json={
                "email": "security@example.com",
                "recovery_code": response.json()["recovery_codes"][0],
                "new_password": PASSWORD,
            },
        ).status_code
        == 200
    )


def test_all_medical_mutations_preferences_and_deletion_are_scoped_to_session():
    alice, bob = TestClient(app), TestClient(app)
    owner, a = register(alice, "alice@example.com")
    _, b = register(bob, "bob@example.com")
    created = alice.post("/api/treatments", json=_treatment_payload(), headers=a).json()
    treatment, dose = created["treatment"], created["doses"][0]
    assert (
        bob.patch(f"/api/treatments/{treatment['id']}", json={"instructions": "unauthorized"}, headers=b).status_code
        == 404
    )
    assert bob.delete(f"/api/treatments/{treatment['id']}", headers=b).status_code == 404
    for action in ("taken", "skipped", "pending"):
        assert bob.patch(f"/api/doses/{dose['id']}/{action}", json={}, headers=b).status_code == 404
    assert alice.post("/api/privacy/deletion-request", headers=a).status_code == 201
    assert bob.get("/api/privacy/deletion-request", headers=b).status_code == 204
    assert alice.patch("/api/notifications/preferences", json={"enabled": True}, headers=a).status_code == 200
    assert not bob.get("/api/notifications/preferences", headers=b).json()["enabled"]
    assert bob.get("/api/treatments", params={"user_id": owner["user"]["id"]}, headers=b).json() == []
    assert (
        bob.request(
            "DELETE",
            "/api/privacy/account",
            json={"password": PASSWORD, "confirmation": "ELIMINAR", "user_id": owner["user"]["id"]},
            headers=b,
        ).status_code
        == 422
    )
    assert alice.get("/api/treatments", headers=a).json()[0]["id"] == treatment["id"]


def test_unexpected_api_failure_does_not_log_sql_or_medical_payload(caplog):
    from app.repositories.registry import get_treatment_service

    class FailingService:
        async def list_treatments(self, user_id):
            raise RuntimeError("private-medical-payload secret-database-password")

    app.dependency_overrides[get_treatment_service] = lambda: FailingService()
    try:
        with caplog.at_level(logging.ERROR):
            response = TestClient(app).get("/api/treatments")
        assert response.status_code == 500 and "private-medical-payload" not in response.text
        assert "request_failed kind=RuntimeError" in caplog.text
        assert "private-medical-payload" not in caplog.text and "secret-database-password" not in caplog.text
    finally:
        app.dependency_overrides.pop(get_treatment_service, None)


def test_stream_failure_does_not_log_or_return_medical_exception(monkeypatch, caplog):
    from app.api import chat

    async def fail(*args):
        yield 'event: tool\ndata: {"name":"synthetic"}\n\n'
        raise RuntimeError("private-tool-content secret-key")

    monkeypatch.setattr(chat, "stream_chat", fail)
    with caplog.at_level(logging.WARNING):
        response = TestClient(app).post(
            "/api/chat/stream", json={"messages": [{"role": "user", "content": "Pregunta sintetica"}]}
        )
    assert response.status_code == 200 and "event: error" in response.text
    assert "private-tool-content" not in response.text and "private-tool-content" not in caplog.text
    assert "secret-key" not in caplog.text
