import re
from urllib.parse import urlsplit


def validate_test_database(url):
    if not url:
        return
    try:
        parsed = urlsplit(url)
        name = parsed.path.removeprefix("/")
        if parsed.scheme not in {"postgresql", "postgresql+asyncpg"} or not re.fullmatch(
            r"app_medica_(?:test_[a-z0-9_]+|cp[0-9]+_[a-z0-9_]+)", name
        ):
            raise ValueError
    except (TypeError, ValueError):
        raise ValueError(
            "TEST_DATABASE_URL must name a disposable verification/test database; no URL is printed."
        ) from None
