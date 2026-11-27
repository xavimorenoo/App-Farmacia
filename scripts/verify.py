"""Run production-code verification in a disposable, independently owned stack."""

import argparse
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
COMPOSE = ROOT / "compose.test.yml"
PROTECTED_PORTS = {8080, 8081, 8001, 5432, 5173}


def configure_console(*streams):
    for stream in streams:
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")


def browser_failures(report):
    """Expose only source coordinates and fixed categories, never report payloads."""
    failures = []

    def visit(suite):
        for spec in suite.get("specs", []):
            filename = str(spec.get("file", "")).replace("\\", "/").rsplit("/", 1)[-1]
            if not re.fullmatch(r"[A-Za-z0-9_-]+\.spec\.[jt]sx?", filename):
                filename = "withheld"
            for test in spec.get("tests", []):
                for result in test.get("results", []):
                    if result.get("status") not in {"failed", "timedOut", "interrupted"}:
                        continue
                    errors = result.get("errors") or [result.get("error", {})]
                    for error in errors:
                        message = str(error.get("message", "")).partition("\n")[0]
                        matcher = re.search(
                            r"\b(toHaveValue|toBeEnabled|toBeVisible|toBeGreaterThan|toHaveCount|toBe|toEqual)\b",
                            message,
                        )
                        location = error.get("location") or {}
                        line = location.get("line", spec.get("line"))
                        reason = "assertion" if matcher else "other"
                        if "execution context was destroyed" in message.lower():
                            reason = "navigation"
                        elif "target page, context or browser has been closed" in message.lower():
                            reason = "closed"
                        failures.append(
                            {
                                "file": filename,
                                "line": line if type(line) is int and 0 < line <= 1_000_000 else None,
                                "status": result["status"],
                                "assertion": matcher.group(1) if matcher else "other",
                                "reason": reason,
                                "timeout": result["status"] == "timedOut"
                                or "timeout" in message.lower()
                                or "timed out" in message.lower(),
                            }
                        )
        for child in suite.get("suites", []):
            visit(child)

    for suite in report.get("suites", []):
        visit(suite)
    return failures[:20]


def validate_project(project):
    if not re.fullmatch(r"app-medica-test-[a-f0-9]{12}", project):
        raise ValueError("Only a generated verification project may be managed.")


def choose_port(requested=0):
    if requested in PROTECTED_PORTS or not 0 <= requested <= 65535:
        raise ValueError("Choose a separate test port, not an application/database port.")
    with socket.socket() as connection:
        connection.bind(("127.0.0.1", requested))
        return connection.getsockname()[1]


def compose_command(project, *arguments):
    validate_project(project)
    return ["docker", "compose", "-f", str(COMPOSE), "-p", project, *arguments]


def cleanup_command(project):
    return compose_command(project, "--profile", "operations", "down", "--remove-orphans")


def remaining_containers_command(project):
    validate_project(project)
    return ["docker", "ps", "-aq", "--filter", f"label=com.docker.compose.project={project}"]


def cleanup_project(project):
    validate_project(project)
    env = {key: value for key, value in os.environ.items() if not key.startswith("COMPOSE_")}
    # Down only needs configuration interpolation, never the discarded runtime keys.
    env.update(
        {
            "COMPOSE_PROJECT_NAME": project,
            "TEST_APP_PORT": "3280",
            "TEST_POSTGRES_PASSWORD": "unused-owned-test-cleanup",
            "TEST_JWT_SECRET": "unused-owned-test-cleanup-at-least-32-characters",
            "TEST_VAPID_PUBLIC_KEY": "",
            "TEST_VAPID_PRIVATE_KEY": "",
        }
    )
    result = subprocess.run(cleanup_command(project), cwd=ROOT, env=env)
    if result.returncode:
        return result.returncode
    remaining = subprocess.run(remaining_containers_command(project), cwd=ROOT, env=env, capture_output=True, text=True)
    return remaining.returncode or (1 if remaining.stdout.strip() else 0)


class Verification:
    def __init__(self, args):
        self.project = "app-medica-test-" + uuid4().hex[:12]
        self.port = choose_port(args.port)
        self.output = Path(tempfile.mkdtemp(prefix="app-medica-verification-"))
        self.args = args
        self.secrets = [secrets.token_hex(24), secrets.token_urlsafe(48)]
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("COMPOSE_")}
        self.env.update(
            {
                "COMPOSE_FILE": str(COMPOSE),
                "COMPOSE_PROJECT_NAME": self.project,
                "TEST_POSTGRES_PASSWORD": self.secrets[0],
                "TEST_JWT_SECRET": self.secrets[1],
                "TEST_APP_PORT": str(self.port),
                "TEST_OLLAMA_MODEL": args.ollama_model,
                "TEST_OLLAMA_BASE_URL": args.ollama_url,
                "TEST_VAPID_PUBLIC_KEY": "",
                "TEST_VAPID_PRIVATE_KEY": "",
                "PLAYWRIGHT_BASE_URL": f"http://localhost:{self.port}",
                "APP_MEDICA_TEST_PROJECT": self.project,
                "APP_MEDICA_TEST_PROFILE": args.profile,
                "PLAYWRIGHT_OUTPUT_DIR": str(self.output / "browser"),
                "PLAYWRIGHT_JSON_OUTPUT_FILE": str(self.output / "browser-results.json"),
                "PLAYWRIGHT_HTML_OUTPUT_DIR": str(self.output / "html"),
                "PLAYWRIGHT_REQUIRE_NO_SKIPS": "1",
                "PLAYWRIGHT_BROWSER": getattr(args, "browser", "msedge"),
                "VITE_API_BASE_URL": "",
            }
        )
        self.stages = []

    def redact(self, text):
        for value in self.secrets:
            text = text.replace(value, "[REDACTED]")
        return text

    def command(self, label, command, *, cwd=ROOT, timeout=1800, private=False):
        print(f"{label}...", flush=True)
        start = time.monotonic()
        result = subprocess.run(
            command,
            cwd=cwd,
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        elapsed = round(time.monotonic() - start, 2)
        self.stages.append({"stage": label, "exit_code": result.returncode, "seconds": elapsed})
        if not private:
            output = self.redact(result.stdout + result.stderr)
            (self.output / f"{len(self.stages):02d}.log").write_text(output, encoding="utf-8")
            print("\n".join(output.splitlines()[-12:]), flush=True)
        if result.returncode:
            if label == "Browser desktop mobile":
                try:
                    report = json.loads((self.output / "browser-results.json").read_text(encoding="utf-8"))
                    for failure in browser_failures(report):
                        print("Browser failure coordinates: " + json.dumps(failure), flush=True)
                except (OSError, ValueError, AttributeError, TypeError):
                    print("Browser failure coordinates unavailable; raw reports remain private.", flush=True)
            raise RuntimeError(f"{label} failed (exit {result.returncode}); see the private test report directory.")
        return result.stdout

    def compose(self, label, *arguments, **kwargs):
        return self.command(label, compose_command(self.project, *arguments), **kwargs)

    def check_ownership(self):
        raw = self.compose("Verify disposable database mount", "ps", "-q", "postgres", private=True)
        identifier = raw.strip()
        if not identifier:
            raise RuntimeError("The verification database container was not created.")
        inspected = self.command("Check container ownership", ["docker", "inspect", identifier], private=True)
        container = json.loads(inspected)[0]
        if (
            container["Config"]["Labels"].get("com.docker.compose.project") != self.project
            or "/var/lib/postgresql/data" not in container["HostConfig"].get("Tmpfs", {})
            or any(mount.get("Type") == "volume" for mount in container.get("Mounts", []))
        ):
            raise RuntimeError("Verification requires its own tmpfs database, not a persistent volume.")

    def verify_backup(self):
        from database import DatabaseTools

        print("PostgreSQL binary backup and restore check...", flush=True)
        started = time.monotonic()
        tools = DatabaseTools(COMPOSE, self.project, self.env)
        source = "app_medica_test_repositories"
        restored = None
        try:
            tools.sql(
                source,
                """BEGIN;
INSERT INTO users (id,email,display_name,password_hash,role,timezone,is_active,created_at,updated_at)
VALUES ('verification-backup','backup@example.invalid','Synthetic','unused','user','UTC',true,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP);
INSERT INTO treatments (id,user_id,medicine_name,dosage_text,start_date,end_date,frequency_type,specific_times,status,source,reminder_enabled,reminder_minutes_before,timezone,version,created_at,updated_at)
VALUES ('verification-treatment','verification-backup','Not a medicine','Synthetic',CURRENT_DATE,CURRENT_DATE,'specific_times','["09:00"]','active','manual',false,10,'UTC',1,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP);
INSERT INTO doses (id,user_id,treatment_id,medicine_name,dosage_text,scheduled_at,status,notification_scheduled,notification_sent,version,created_at,updated_at)
VALUES ('verification-dose','verification-backup','verification-treatment','Not a medicine','Synthetic',CURRENT_TIMESTAMP,'taken',false,false,1,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP);
COMMIT;""",
            )
            path = tools.backup(self.output / "synthetic-postgresql.dump", source)
            restored, _revision = tools.restore_check(path, keep=True)
            if tools.sql(
                restored,
                "SELECT count(*) FROM users WHERE id='verification-backup'; SELECT count(*) FROM treatments WHERE id='verification-treatment'; SELECT count(*) FROM doses WHERE id='verification-dose'",
            ).splitlines() != ["1", "1", "1"]:
                raise RuntimeError("Synthetic backup did not restore its user, treatment and dose.")
        finally:
            if restored:
                tools.sql("postgres", f'DROP DATABASE "{restored}" WITH (FORCE)')
        self.stages.append(
            {
                "stage": "PostgreSQL binary backup and restore check",
                "exit_code": 0,
                "seconds": round(time.monotonic() - started, 2),
            }
        )
        print("Synthetic user, treatment and dose restored; generated restore database removed.", flush=True)

    def verify_readiness_outage(self):
        started = time.monotonic()
        origin = f"http://localhost:{self.port}"
        self.compose("Pause owned PostgreSQL for readiness regression", "pause", "postgres")
        try:
            with urlopen(origin + "/health/live", timeout=6) as response:
                if response.status != 200 or json.load(response) != {"status": "ok"}:
                    raise RuntimeError("Liveness failed during the database outage.")
            probe_started = time.monotonic()
            try:
                response = urlopen(origin + "/health/ready", timeout=6)
            except HTTPError as error:
                response = error
            with response:
                if response.status != 503 or json.load(response) != {"status": "not_ready"}:
                    raise RuntimeError("Readiness must report a generic 503 during the database outage.")
            if time.monotonic() - probe_started > 4:
                raise RuntimeError("The readiness outage response exceeded its time budget.")
        finally:
            self.compose("Unpause owned PostgreSQL after readiness regression", "unpause", "postgres")
        self.wait_for_readiness()
        self.stages.append(
            {
                "stage": "Database readiness outage and recovery",
                "exit_code": 0,
                "seconds": round(time.monotonic() - started, 2),
            }
        )
        print("Database outage: live=200, ready=503 within budget; recovered to ready=200.", flush=True)

    def wait_for_readiness(self):
        origin = f"http://localhost:{self.port}"
        for _ in range(15):
            try:
                with urlopen(origin + "/health/ready", timeout=6) as response:
                    if response.status == 200 and json.load(response) == {"status": "ready"}:
                        break
            except (HTTPError, URLError, TimeoutError):
                pass
            time.sleep(1)
        else:
            raise RuntimeError("Readiness did not recover after the operational change.")

    def verify_backend_recreation(self):
        frontend = self.compose(
            "Locate unchanged frontend before backend replacement", "ps", "-q", "frontend", private=True
        ).strip()
        self.compose(
            "Recreate owned API and MCP without restarting frontend",
            "up",
            "-d",
            "--no-deps",
            "--force-recreate",
            "--wait",
            "backend",
            "mcp",
        )
        self.wait_for_readiness()
        after = self.compose(
            "Verify frontend was not restarted for DNS recovery", "ps", "-q", "frontend", private=True
        ).strip()
        if not frontend or after != frontend:
            raise RuntimeError("Backend replacement must recover without replacing the frontend.")
        print("Backend replacement recovered through the unchanged Nginx container.", flush=True)

    def run(self):
        print(
            f"Project: {self.project}\nTemporary URL: http://localhost:{self.port}\nReports: {self.output}", flush=True
        )
        failure = None
        try:
            self.command("Docker preflight", ["docker", "info", "--format", "{{.ServerVersion}}"], timeout=30)
            self.compose("Validate test configuration", "config", "-q")
            self.compose("Build production images", "build", "postgres", "backend", "frontend")
            keys = self.compose(
                "Generate disposable VAPID keys",
                "run",
                "--rm",
                "--no-deps",
                "--entrypoint",
                "python",
                "backend",
                "-m",
                "app.cli",
                "generate-vapid",
                private=True,
            )
            for line in keys.splitlines():
                name, separator, value = line.partition("=")
                if separator and value.strip() and name in {"VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY"}:
                    self.env[f"TEST_{name}"] = value.strip()
                    self.secrets.append(value.strip())
            if not self.env["TEST_VAPID_PUBLIC_KEY"] or not self.env["TEST_VAPID_PRIVATE_KEY"]:
                raise RuntimeError("Disposable VAPID generation failed.")
            self.compose("Start isolated stack", "up", "-d", "--wait", "--wait-timeout", "180", timeout=240)
            self.check_ownership()
            self.compose(
                "Create separate repository test database",
                "exec",
                "-T",
                "postgres",
                "psql",
                "-v",
                "ON_ERROR_STOP=1",
                "-U",
                "app_medica",
                "-d",
                "postgres",
                "-c",
                "CREATE DATABASE app_medica_test_repositories",
            )
            migration = (
                "import os; from urllib.parse import urlsplit; "
                "os.environ['DATABASE_URL']=urlsplit(os.environ['DATABASE_URL'])"
                "._replace(path='/app_medica_test_repositories').geturl(); "
                "import asyncio; from app.infrastructure.operations.migrations import migrate_database; "
                "asyncio.run(migrate_database(os.environ['DATABASE_URL']))"
            )
            self.compose("Migrate repository test database", "exec", "-T", "backend", "python", "-c", migration)
            code = (
                "import os,pytest; from urllib.parse import urlsplit; "
                "os.environ['TEST_DATABASE_URL']=urlsplit(os.environ.pop('DATABASE_URL'))"
                "._replace(path='/app_medica_test_repositories').geturl(); "
                "os.environ.pop('MCP_INTERNAL_URL',None); os.environ['RUN_REAL_OCR']='1'; "
                "os.environ['RUN_MIGRATION_TESTS']='1'; "
                "raise SystemExit(pytest.main(['-q','--require-integrations','--tb=short',"
                "'--junitxml=/tmp/verification-backend.xml']))"
            )
            self.compose("Backend PostgreSQL OCR migrations security", "exec", "-T", "backend", "python", "-c", code)
            self.compose(
                "Export backend report", "cp", "backend:/tmp/verification-backend.xml", str(self.output / "backend.xml")
            )
            untouched = self.compose(
                "Check browser database has no repository-test users",
                "exec",
                "-T",
                "postgres",
                "psql",
                "-v",
                "ON_ERROR_STOP=1",
                "-U",
                "app_medica",
                "-d",
                "app_medica_verification",
                "-tA",
                "-c",
                "SELECT count(*) FROM users",
            )
            if untouched.strip() != "0":
                raise RuntimeError("Repository tests must not populate the migrated browser database.")
            self.compose(
                "Python compile", "exec", "-T", "backend", "python", "-m", "compileall", "-q", "app", "alembic"
            )
            npm = "npm.cmd" if os.name == "nt" else "npm"
            self.command("Frontend unit tests", [npm, "test", "--", "--maxWorkers=2"], cwd=ROOT / "frontend")
            self.command(
                "Frontend production build for worker update tests", [npm, "run", "build"], cwd=ROOT / "frontend"
            )
            arguments = [npm, "run", "test:e2e", "--", "--workers=1", "--reporter=list,json"]
            self.command("Browser desktop mobile", arguments, cwd=ROOT / "frontend", timeout=2400)
            report = json.loads((self.output / "browser-results.json").read_text(encoding="utf-8"))
            if report["stats"].get("skipped") or report["stats"].get("unexpected"):
                raise RuntimeError("Verification does not accept skipped or unexpectedly failing browser tests.")
            self.verify_backup()
            self.verify_readiness_outage()
            self.verify_backend_recreation()
            self.compose(
                "Validate HTTPS-only HSTS template",
                "run",
                "--rm",
                "--no-deps",
                "-e",
                "APP_HSTS_HEADER=max-age=31536000",
                "frontend",
                "nginx",
                "-t",
            )
            self.compose(
                "Start push-disabled scheduler health check",
                "--profile",
                "operations",
                "up",
                "-d",
                "--wait",
                "scheduler",
            )
            self.compose("Graceful scheduler stop", "stop", "-t", "15", "scheduler")
            identifier = self.compose(
                "Locate stopped test scheduler", "ps", "-a", "-q", "scheduler", private=True
            ).strip()
            stopped = self.command(
                "Verify graceful scheduler exit",
                ["docker", "inspect", "--format", "{{.State.ExitCode}} {{.State.OOMKilled}}", identifier],
            )
            if stopped.strip() != "0 false":
                raise RuntimeError("The verification scheduler did not exit gracefully.")
        except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
            failure = type(exc).__name__
            reason = self.redact(str(exc)) if isinstance(exc, (RuntimeError, ValueError)) else failure
            print(f"Verification stopped: {reason}. No private configuration is printed.", flush=True)
        finally:
            try:
                self.command("Remove only owned test containers", cleanup_command(self.project), timeout=120)
                remaining = self.command(
                    "Verify no owned containers remain",
                    remaining_containers_command(self.project),
                    private=True,
                    timeout=30,
                )
                if remaining.strip():
                    raise RuntimeError("The verification project still has containers after cleanup.")
            except (RuntimeError, OSError, subprocess.TimeoutExpired):
                failure = failure or "CleanupFailed"
                print(f"Cleanup needs attention for {self.project}; the main project was not targeted.", flush=True)
            (self.output / "summary.json").write_text(
                json.dumps(
                    {
                        "project": self.project,
                        "profile": self.args.profile,
                        "failure": failure,
                        "stages": self.stages,
                        "isolation": "standalone compose; generated test project; tmpfs database",
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
        return 1 if failure else 0


def main():
    configure_console(sys.stdout, sys.stderr)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=["full", "core"], default="full")
    parser.add_argument("--browser", choices=["msedge", "chromium"], default="msedge")
    parser.add_argument(
        "--port", type=int, default=0, help="Optional separate localhost port; otherwise assigned by the OS"
    )
    parser.add_argument("--ollama-model", default="qwen3:8b")
    parser.add_argument("--ollama-url", default="http://host.docker.internal:11434")
    parser.add_argument(
        "--cleanup", metavar="GENERATED_TEST_PROJECT", help="Remove only a previously generated test project"
    )
    args = parser.parse_args()
    try:
        if args.cleanup:
            return cleanup_project(args.cleanup)
        return Verification(args).run()
    except (ValueError, OSError):
        print(
            "Cleanup requires a generated test project."
            if args.cleanup
            else "Cannot initialize verification. Check the separate test port and writable temporary directory."
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
