import importlib.util
import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from verification_safety import validate_test_database


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+asyncpg://user:PRIVATE@postgres/app_medica",
        "postgresql+asyncpg://user:PRIVATE@postgres/app_medica_verification",
        "postgresql://user:PRIVATE@localhost/production",
        "sqlite:///app_medica_verification",
    ],
)
def test_rejects_non_disposable_database_without_exposing_credentials(url):
    with pytest.raises(ValueError) as error:
        validate_test_database(url)
    assert "PRIVATE" not in str(error.value)


@pytest.mark.parametrize("name", ["app_medica_test_ab12", "app_medica_cp12_20261020_1"])
def test_accepts_explicit_test_database_names(name):
    validate_test_database(f"postgresql+asyncpg://user:unused@postgres/{name}")


def _runner():
    path = Path(__file__).resolve().parents[2] / "scripts" / "verify.py"
    if not path.exists():
        path = Path("/verification-scripts/verify.py")
    spec = importlib.util.spec_from_file_location("verification_runner", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_compose_commands_cannot_target_the_main_project():
    runner = _runner()
    for project in ("app-medica", "main", "app-medica-test-../../main"):
        with pytest.raises(ValueError):
            runner.compose_command(project, "down")
    command = runner.compose_command("app-medica-test-012345abcdef", "down")
    assert command[-1] == "down" and "--volumes" not in command and "-v" not in command
    assert Path(command[3]).name == "compose.test.yml"


def test_normal_application_ports_are_not_used_for_verification():
    runner = _runner()
    for port in runner.PROTECTED_PORTS:
        with pytest.raises(ValueError):
            runner.choose_port(port)


def test_runner_always_cleans_only_its_project_after_a_failed_stage(monkeypatch, tmp_path):
    runner = _runner()
    monkeypatch.setattr(runner.tempfile, "mkdtemp", lambda **kwargs: str(tmp_path))
    verification = runner.Verification(
        SimpleNamespace(port=0, profile="core", ollama_model="test", ollama_url="http://localhost:11434")
    )
    calls = []

    def command(label, arguments, **kwargs):
        calls.append(arguments)
        if len(calls) == 1:
            raise RuntimeError("Synthetic preflight failure")
        return ""

    monkeypatch.setattr(verification, "command", command)
    assert verification.run() == 1
    cleanup = calls[-2]
    assert cleanup == runner.cleanup_command(verification.project)
    assert cleanup == runner.compose_command(
        verification.project, "--profile", "operations", "down", "--remove-orphans"
    )
    assert calls[-1] == runner.remaining_containers_command(verification.project)
    assert json.loads((tmp_path / "summary.json").read_text())["failure"] == "RuntimeError"


def test_runner_redacts_generated_values_and_overrides_inherited_compose(monkeypatch, tmp_path):
    runner = _runner()
    monkeypatch.setattr(runner.tempfile, "mkdtemp", lambda **kwargs: str(tmp_path))
    monkeypatch.setenv("COMPOSE_FILE", "docker-compose.yml")
    monkeypatch.setenv("COMPOSE_PROJECT_NAME", "app-medica")
    monkeypatch.setenv("VITE_API_BASE_URL", "http://localhost:8001")
    verification = runner.Verification(
        SimpleNamespace(port=0, profile="core", ollama_model="test", ollama_url="http://localhost:11434")
    )
    assert Path(verification.env["COMPOSE_FILE"]).name == "compose.test.yml"
    assert verification.env["COMPOSE_PROJECT_NAME"] == verification.project
    assert verification.env["VITE_API_BASE_URL"] == ""
    assert verification.redact(" ".join(verification.secrets)) == "[REDACTED] [REDACTED]"


def test_strict_integration_gate_also_rejects_collection_time_skips(monkeypatch):
    import conftest

    monkeypatch.setattr(conftest, "_collection_skips", [])
    conftest.pytest_collectreport(SimpleNamespace(skipped=True, nodeid="optional_integration"))
    session = SimpleNamespace(config=SimpleNamespace(getoption=lambda name: True, _verification_skips=[]), exitstatus=0)
    conftest.pytest_sessionfinish(session, 0)
    assert session.exitstatus == pytest.ExitCode.TESTS_FAILED


def test_manual_cleanup_needs_no_private_env_and_refuses_the_main_project(monkeypatch):
    runner = _runner()
    calls = []
    monkeypatch.setenv("COMPOSE_PROJECT_NAME", "app-medica")
    monkeypatch.setenv("TEST_POSTGRES_PASSWORD", "PRIVATE")
    monkeypatch.setattr(
        runner.subprocess,
        "run",
        lambda command, **kwargs: calls.append((command, kwargs)) or SimpleNamespace(returncode=0, stdout=""),
    )
    with pytest.raises(ValueError):
        runner.cleanup_project("app-medica")
    assert calls == []
    project = "app-medica-test-012345abcdef"
    assert runner.cleanup_project(project) == 0
    command, options = calls[0]
    assert command == runner.cleanup_command(project)
    assert calls[1][0] == runner.remaining_containers_command(project)
    assert options["env"]["COMPOSE_PROJECT_NAME"] == project
    assert options["env"]["TEST_POSTGRES_PASSWORD"] != "PRIVATE"


def test_manual_cleanup_rejects_remaining_optional_profile_container(monkeypatch):
    runner = _runner()
    project = "app-medica-test-012345abcdef"

    def command(arguments, **kwargs):
        return SimpleNamespace(
            returncode=0, stdout="remaining-test-container" if arguments[0:2] == ["docker", "ps"] else ""
        )

    monkeypatch.setattr(runner.subprocess, "run", command)
    assert runner.cleanup_project(project) == 1


def test_readiness_outage_always_unpauses_the_owned_database_after_a_failed_probe(monkeypatch, tmp_path):
    from io import BytesIO

    runner = _runner()
    monkeypatch.setattr(runner.tempfile, "mkdtemp", lambda **kwargs: str(tmp_path))
    verification = runner.Verification(
        SimpleNamespace(port=0, profile="core", ollama_model="test", ollama_url="http://localhost:11434")
    )
    calls = []
    monkeypatch.setattr(verification, "compose", lambda label, *args: calls.append(args))

    def response(*args, **kwargs):
        stream = BytesIO(b'{"status":"ok"}')
        stream.status = 200
        return stream

    monkeypatch.setattr(runner, "urlopen", response)
    with pytest.raises(RuntimeError, match="generic 503"):
        verification.verify_readiness_outage()
    assert calls == [("pause", "postgres"), ("unpause", "postgres")]


def test_legacy_windows_console_cannot_abort_a_successful_build_log():
    runner = _runner()
    buffer = io.BytesIO()
    console = io.TextIOWrapper(buffer, encoding="cp1252")
    runner.configure_console(console)
    console.write("App M\u00e9dica \u2713")
    console.flush()
    assert buffer.getvalue().decode("cp1252") == "App M\u00e9dica \\u2713"
    console.detach()


def test_runner_sets_an_explicit_ci_browser_without_inheriting_the_host_choice(monkeypatch, tmp_path):
    runner = _runner()
    monkeypatch.setattr(runner.tempfile, "mkdtemp", lambda **kwargs: str(tmp_path))
    monkeypatch.setenv("PLAYWRIGHT_BROWSER", "unsafe-host-default")
    verification = runner.Verification(
        SimpleNamespace(
            port=0,
            profile="core",
            browser="chromium",
            ollama_model="unused",
            ollama_url="http://localhost:11434",
        )
    )
    assert verification.env["PLAYWRIGHT_BROWSER"] == "chromium"
    assert verification.env["APP_MEDICA_TEST_PROFILE"] == "core"


def test_browser_failure_diagnostics_do_not_expose_assertion_values_or_identity():
    runner = _runner()
    report = {
        "suites": [
            {
                "suites": [
                    {
                        "specs": [
                            {
                                "file": "/private/path/prescription-flow.spec.js",
                                "line": 112,
                                "title": "PRIVATE patient name",
                                "tests": [
                                    {
                                        "projectName": "PRIVATE token",
                                        "results": [
                                            {
                                                "status": "failed",
                                                "errors": [
                                                    {
                                                        "message": "Timed out expect(locator).toHaveValue PRIVATE medicine",
                                                        "location": {"line": 155},
                                                        "stack": "PRIVATE credentials",
                                                    }
                                                ],
                                            }
                                        ],
                                    }
                                ],
                            }
                        ]
                    }
                ]
            }
        ]
    }
    diagnostics = runner.browser_failures(report)
    assert diagnostics == [
        {
            "file": "prescription-flow.spec.js",
            "line": 155,
            "status": "failed",
            "assertion": "toHaveValue",
            "reason": "assertion",
            "timeout": True,
        }
    ]
    assert "PRIVATE" not in json.dumps(diagnostics)
    assert runner.browser_failures({"suites": []}) == []


def test_browser_failure_diagnostics_reject_unstructured_names_and_lines():
    runner = _runner()
    spec = {
        "file": "PRIVATE identity.js",
        "line": "PRIVATE secret",
        "tests": [{"results": [{"status": "timedOut", "error": {"message": "PRIVATE"}}]}],
    }
    diagnostics = runner.browser_failures({"suites": [{"specs": [spec]}]})
    assert diagnostics == [
        {
            "file": "withheld",
            "line": None,
            "status": "timedOut",
            "assertion": "other",
            "reason": "other",
            "timeout": True,
        }
    ]
    assert "PRIVATE" not in json.dumps(diagnostics)


@pytest.mark.parametrize(
    "header,reason",
    [
        ("Error: page.evaluate: Execution context was destroyed", "navigation"),
        ("Error: Target page, context or browser has been closed", "closed"),
        ("Error: PRIVATE reason", "other"),
    ],
)
def test_browser_diagnostics_never_classify_assertions_from_the_code_excerpt(header, reason):
    runner = _runner()
    error = {"message": header + "\n\n  221 | await expect(PRIVATE).toBeVisible()"}
    result = {"status": "failed", "errors": [error]}
    report = {"suites": [{"specs": [{"file": "pwa.spec.js", "tests": [{"results": [result]}]}]}]}
    diagnostics = runner.browser_failures(report)
    assert diagnostics[0]["reason"] == reason
    assert diagnostics[0]["assertion"] == "other"
    assert "PRIVATE" not in json.dumps(diagnostics)
