import base64
import os

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.main import app


def test_push_enrollment_is_validated_and_scoped_to_the_authenticated_account():
    client = TestClient(app)

    def register(email):
        response = client.post(
            "/api/auth/register",
            json={
                "email": email,
                "display_name": "Synthetic push",
                "password": "Synthetic-push-test-12345",
                "timezone": "UTC",
            },
        )
        assert response.status_code == 201
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    alice, bob = register("alice-push@example.com"), register("bob-push@example.com")
    public = (
        ec.generate_private_key(ec.SECP256R1())
        .public_key()
        .public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    )

    def encode(data):
        return base64.urlsafe_b64encode(data).decode().rstrip("=")

    endpoint = "https://fcm.googleapis.com/send/synthetic-api"
    payload = {"endpoint": endpoint, "keys": {"p256dh": encode(public), "auth": encode(os.urandom(16))}}
    first = client.post("/api/push/subscriptions", headers=alice, json=payload)
    assert first.status_code == 201
    assert set(first.json()) == {"id", "created_at", "user_agent"}
    assert client.post("/api/push/subscriptions", headers=alice, json=payload).json()["id"] == first.json()["id"]
    assert client.post("/api/push/subscriptions", headers=bob, json=payload).status_code == 409
    assert not client.post("/api/push/subscriptions/status", headers=bob, json={"endpoint": endpoint}).json()[
        "registered"
    ]
    assert (
        client.request("DELETE", "/api/push/subscriptions", headers=bob, json={"endpoint": endpoint}).status_code == 200
    )
    assert client.post("/api/push/subscriptions/status", headers=alice, json={"endpoint": endpoint}).json()[
        "registered"
    ]
    assert (
        client.post(
            "/api/push/subscriptions", headers=alice, json={**payload, "endpoint": "https://127.0.0.1/private"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/push/subscriptions", headers=alice, json={**payload, "keys": {"p256dh": "a" * 87, "auth": "a" * 22}}
        ).status_code
        == 422
    )
