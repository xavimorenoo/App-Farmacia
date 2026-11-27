import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from requests import Response, Timeout

from app.domain.notifications.endpoints import validate_push_endpoint
from app.infrastructure.notifications.webpush import NoRedirectSession, resolve_public_host, send_webpush
from app.workers.notification_worker import GENERIC_PAYLOAD


NOW = datetime(2030, 1, 1, 12, tzinfo=UTC)


def send_case(**changes):
    job = SimpleNamespace(
        endpoint="https://fcm.googleapis.com/fcm/send/synthetic",
        p256dh="synthetic",
        auth="synthetic",
        expires_at=NOW + timedelta(minutes=30),
    )
    settings = SimpleNamespace(vapid_private_key="synthetic", vapid_subject="mailto:test@example.invalid")
    sender = changes.pop("send", Mock())
    return send_webpush(job, settings, GENERIC_PAYLOAD, send=sender, resolve=lambda _: None, now=NOW, **changes), sender


def test_payload_is_fixed_and_contains_no_identifiers_or_medical_fields():
    assert json.loads(GENERIC_PAYLOAD) == {
        "title": "App Medica",
        "body": "Tienes una toma pendiente. Abre App Medica para consultar tu pauta.",
        "url": "/hoy",
    }
    result, sender = send_case()
    assert result.status == "sent"
    kwargs = sender.call_args.kwargs
    assert kwargs["data"] == GENERIC_PAYLOAD and kwargs["timeout"] == 10 and kwargs["ttl"] == 1800
    assert kwargs["requests_session"].trust_env is False


@pytest.mark.parametrize(
    "status,expected",
    [(201, "sent"), (404, "gone"), (410, "gone"), (429, "retry"), (503, "retry"), (302, "failed"), (403, "failed")],
)
def test_transport_classifies_provider_status_and_retry_after(status, expected):
    response = Response()
    response.status_code = status
    response.headers["Retry-After"] = "120"
    result, _ = send_case(send=Mock(return_value=response))
    assert result.status == expected
    if expected == "retry":
        assert result.retry_after_seconds == 120


def test_network_failure_does_not_expose_capability_urls():
    result, _ = send_case(send=Mock(side_effect=Timeout("https://secret-capability.example/private")))
    assert result.error == "network_failure" and result.status == "retry"


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/send/test",
        "https://127.0.0.1/private",
        "https://localhost/private",
        "https://fcm.googleapis.com.evil.test/private",
        "https://user@fcm.googleapis.com/private",
        "https://fcm.googleapis.com:8443/private",
        "https://fcm.googleapis.com/private#fragment",
        "https://evil.test/private",
        "https://fcm.googleapis.com/",
    ],
)
def test_endpoint_allowlist_cannot_be_bypassed(endpoint):
    with pytest.raises(ValueError):
        validate_push_endpoint(endpoint)


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://fcm.googleapis.com/send/test",
        "https://updates.push.services.mozilla.com/wpush/test",
        "https://web.push.apple.com/test",
        "https://wns2.notify.windows.com/test",
        "https://a.cloudmessaging.edge.microsoft.com/test",
    ],
)
def test_known_push_provider_endpoints_are_accepted(endpoint):
    validate_push_endpoint(endpoint)


def test_dns_private_addresses_and_redirects_are_rejected():
    with patch("socket.getaddrinfo", return_value=[(None, None, None, None, ("127.0.0.1", 443))]):
        with pytest.raises(ValueError):
            resolve_public_host("fcm.googleapis.com")
    with patch("requests.Session.request") as request:
        NoRedirectSession().request("POST", "https://fcm.googleapis.com/send/test", allow_redirects=True)
        assert request.call_args.kwargs["allow_redirects"] is False
