import ipaddress
import socket
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

from pywebpush import WebPushException, webpush
from requests import RequestException, Session

from app.application.notifications.delivery import PushResult
from app.domain.notifications.endpoints import validate_push_endpoint


def resolve_public_host(host: str) -> None:
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(row[4][0]).is_global for row in addresses):
        raise ValueError("blocked_address")


class NoRedirectSession(Session):
    def request(self, method, url, **kwargs):
        kwargs["allow_redirects"] = False
        return super().request(method, url, **kwargs)


def send_webpush(job, settings, payload: str, *, send=webpush, resolve=resolve_public_host, now=None) -> PushResult:
    now = now or datetime.now(UTC)
    try:
        validate_push_endpoint(job.endpoint)
        resolve(urlsplit(job.endpoint).hostname)
        with NoRedirectSession() as session:
            session.trust_env = False
            response = send(
                subscription_info={"endpoint": job.endpoint, "keys": {"p256dh": job.p256dh, "auth": job.auth}},
                data=payload,
                vapid_private_key=settings.vapid_private_key,
                vapid_claims={"sub": settings.vapid_subject},
                requests_session=session,
                timeout=10,
                ttl=max(0, min(1800, int((job.expires_at - now).total_seconds()))),
            )
        status = getattr(response, "status_code", 201)
        if isinstance(status, int) and not 200 <= status < 300:
            return _http_result(status, getattr(response, "headers", {}), now)
        return PushResult("sent")
    except WebPushException as exc:
        response = getattr(exc, "response", None)
        status = getattr(response, "status_code", None)
        return _http_result(status, getattr(response, "headers", {}), now)
    except (RequestException, OSError):
        return PushResult("retry", "network_failure")
    except (ValueError, TypeError):
        return PushResult("failed", "invalid_subscription")


def _http_result(status, headers, now):
    if status in (404, 410):
        return PushResult("gone", f"http_{status}")
    if status is None or status in (408, 429) or isinstance(status, int) and status >= 500:
        retry_after = None
        try:
            value = headers.get("Retry-After", "")
            retry_after = int(value) if value.isdigit() else int((parsedate_to_datetime(value) - now).total_seconds())
            retry_after = max(0, min(retry_after, 900))
        except (ValueError, TypeError, AttributeError, OverflowError):
            pass
        return PushResult("retry", f"http_{status}" if status else "provider_failure", retry_after)
    return PushResult("failed", f"http_{status}")
