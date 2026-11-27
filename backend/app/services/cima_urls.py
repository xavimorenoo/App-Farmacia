from urllib.parse import urlparse

OFFICIAL_AEMPS_HOSTS = frozenset({"cima.aemps.es", "aemps.gob.es", "www.aemps.gob.es"})


def is_official_document_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return (
            not any(character.isspace() or ord(character) < 32 for character in url)
            and parsed.scheme == "https"
            and parsed.hostname in OFFICIAL_AEMPS_HOSTS
            and parsed.port in (None, 443)
            and parsed.username is None
            and parsed.password is None
        )
    except (TypeError, ValueError):
        return False
