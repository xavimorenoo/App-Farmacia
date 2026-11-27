import os

import pytest
from verification_safety import validate_test_database


os.environ["APP_ENV"] = "test"
os.environ["ALLOW_IN_MEMORY_REPOSITORY"] = "true"
os.environ["JWT_SECRET"] = "test-secret-at-least-32-characters-long"
os.environ["COOKIE_SECURE"] = "false"
_collection_skips = []


def pytest_addoption(parser):
    parser.addoption(
        "--require-integrations", action="store_true", help="Require PostgreSQL, real OCR, migration tests and no skips"
    )


def pytest_configure(config):
    _collection_skips.clear()
    if os.getenv("DATABASE_URL"):
        raise pytest.UsageError(
            "Unset DATABASE_URL before pytest; only an explicitly disposable TEST_DATABASE_URL is permitted."
        )
    try:
        validate_test_database(os.getenv("TEST_DATABASE_URL"))
    except ValueError as exc:
        raise pytest.UsageError(str(exc)) from None
    if config.getoption("--require-integrations") and not (
        os.getenv("TEST_DATABASE_URL") and os.getenv("RUN_REAL_OCR") == "1" and os.getenv("RUN_MIGRATION_TESTS") == "1"
    ):
        raise pytest.UsageError(
            "Full verification requires disposable PostgreSQL, RUN_REAL_OCR=1 and RUN_MIGRATION_TESTS=1."
        )
    config._verification_skips = []


def pytest_collection_modifyitems(items):
    for item in items:
        name = item.path.name
        if name in {
            "test_account_postgres.py",
            "test_calendar_postgres_concurrency.py",
            "test_cima_postgres.py",
            "test_notification_worker_postgres.py",
            "test_prescription_postgres.py",
            "test_treatment_postgres_integration.py",
            "test_account_migration.py",
            "test_notifications_migration.py",
            "test_operations_postgres.py",
        }:
            item.add_marker(pytest.mark.postgres)
        if name in {"test_account_migration.py", "test_notifications_migration.py"}:
            item.add_marker(pytest.mark.migration)
        if "security" in name or name in {"test_auth_and_isolation.py", "test_assistant_evidence_audit.py"}:
            item.add_marker(pytest.mark.security)
        if name in {"test_ocr_pipeline.py", "test_ocr_characterization.py", "test_recetas.py"}:
            item.add_marker(pytest.mark.ocr)
        if "architecture" in item.name or "dependency_direction" in item.name:
            item.add_marker(pytest.mark.architecture)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.skipped:
        item.config._verification_skips.append(item.nodeid)


def pytest_collectreport(report):
    if report.skipped:
        _collection_skips.append(report.nodeid)


def pytest_sessionfinish(session, exitstatus):
    if session.config.getoption("--require-integrations") and (session.config._verification_skips or _collection_skips):
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


@pytest.fixture(autouse=True)
def reset_memory_repositories():
    from app.api.auth import _attempts
    from app.repositories.registry import (
        memory_auth_repository,
        memory_privacy_repository,
        memory_push_repository,
    )
    from app.infrastructure.persistence.memory.treatments import memory_treatment_store
    from app.services.receta_repository import memory_prescription_repository

    memory_auth_repository.clear()
    memory_push_repository.clear()
    memory_privacy_repository.clear()
    memory_treatment_store.clear()
    memory_prescription_repository.clear()
    _attempts.clear()
    yield
    memory_auth_repository.clear()
    memory_push_repository.clear()
    memory_privacy_repository.clear()
    memory_treatment_store.clear()
    memory_prescription_repository.clear()
    _attempts.clear()
