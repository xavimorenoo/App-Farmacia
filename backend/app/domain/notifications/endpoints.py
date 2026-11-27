from urllib.parse import urlsplit

EXACT_HOSTS = {"fcm.googleapis.com", "updates.push.services.mozilla.com"}
PROVIDER_SUFFIXES = (".push.apple.com", ".notify.windows.com", ".cloudmessaging.edge.microsoft.com")


def validate_push_endpoint(value: str) -> str:
    try:
        url = urlsplit(value)
        host = url.hostname or ""
        allowed = host in EXACT_HOSTS or any(
            host.endswith(suffix) and host != suffix[1:] for suffix in PROVIDER_SUFFIXES
        )
        if (
            len(value) > 4096
            or url.scheme != "https"
            or not allowed
            or url.port not in (None, 443)
            or url.username
            or url.password
            or url.fragment
            or not url.path
            or url.path == "/"
        ):
            raise ValueError
    except (ValueError, TypeError) as exc:
        raise ValueError("El endpoint push debe ser HTTPS de un proveedor de navegador permitido.") from exc
    return value
