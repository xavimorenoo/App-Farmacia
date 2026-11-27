from dataclasses import replace

import pytest

from app.core.config import get_settings
from app.core.security import validate_security_configuration


@pytest.mark.parametrize(
    "changes,origins",
    [
        ({"jwt_secret": "short"}, ["https://app.example.com"]),
        ({"jwt_secret": "replace-with-at-least-32-random-characters"}, ["https://app.example.com"]),
        ({"cookie_secure": False}, ["https://app.example.com"]),
        ({}, ["http://app.example.com"]),
        ({}, ["*"]),
        ({"allow_in_memory_repository": True}, ["https://app.example.com"]),
        ({"auto_create_tables": True}, ["https://app.example.com"]),
        ({"access_token_minutes": 0}, ["https://app.example.com"]),
        ({"refresh_token_days": 999}, ["https://app.example.com"]),
        ({"smtp_username": "synthetic", "smtp_starttls": False, "smtp_use_ssl": False}, ["https://app.example.com"]),
    ],
)
def test_production_rejects_insecure_configuration(changes, origins):
    defaults = dict(
        app_env="production",
        database_url="postgresql://not-used",
        allow_in_memory_repository=False,
        auto_create_tables=False,
        cookie_secure=True,
        jwt_secret="synthetic-key-not-for-production-123456",
    )
    with pytest.raises(RuntimeError):
        validate_security_configuration(replace(get_settings(), **(defaults | changes)), origins)


def test_local_docker_exception_is_limited_to_loopback_origins():
    settings = replace(
        get_settings(),
        app_env="production",
        allow_in_memory_repository=False,
        auto_create_tables=False,
        cookie_secure=False,
    )
    validate_security_configuration(settings, ["http://localhost:8080", "http://127.0.0.1:8080"])
    with pytest.raises(RuntimeError):
        validate_security_configuration(settings, ["http://192.0.2.1:8080"])
