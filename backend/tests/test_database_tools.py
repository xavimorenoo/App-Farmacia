import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


def tools_module(monkeypatch, tmp_path):
    path = Path(__file__).resolve().parents[2] / "scripts" / "database.py"
    if not path.exists():
        path = Path("/verification-scripts/database.py")
    spec = importlib.util.spec_from_file_location("database_tools", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "ROOT", tmp_path / "repo")
    module.ROOT.mkdir()
    return module


def test_backups_are_binary_safe_outside_the_repo_and_never_overwrite(monkeypatch, tmp_path):
    module = tools_module(monkeypatch, tmp_path)
    tools = module.DatabaseTools()
    calls = []

    def dump(*args, **kwargs):
        calls.append(args)
        kwargs["output_file"].write(b"PGDMP\x00\xff\x80\r\n")

    monkeypatch.setattr(tools, "execute", dump)
    path = tools.backup(tmp_path / "private.dump")
    assert path.read_bytes() == b"PGDMP\x00\xff\x80\r\n"
    assert json.loads(path.with_suffix(".dump.json").read_text())["sha256"] == module.digest(path)
    with pytest.raises(ValueError):
        tools.backup(path)
    with pytest.raises(ValueError):
        tools.backup(module.ROOT / "unsafe.dump")
    assert len(calls) == 1


def test_restore_always_uses_a_new_generated_database_and_cleans_it(monkeypatch, tmp_path):
    module = tools_module(monkeypatch, tmp_path)
    tools = module.DatabaseTools()
    path = tmp_path / "private.dump"
    path.write_bytes(b"PGDMP synthetic")
    path.with_suffix(".dump.json").write_text(
        json.dumps({"format": "postgresql-custom", "sha256": module.digest(path)})
    )
    sql = []

    def statement(database, query):
        sql.append((database, query))
        return "20261019_0006" if query.startswith("SELECT version_num") else "0"

    monkeypatch.setattr(tools, "sql", statement)
    monkeypatch.setattr(tools, "execute", lambda *args, **kwargs: None)
    name, revision = tools.restore_check(path)
    assert name.startswith("app_medica_restore_") and revision == "20261019_0006"
    assert sql[0] == ("postgres", f'CREATE DATABASE "{name}"')
    assert sql[-1] == ("postgres", f'DROP DATABASE "{name}" WITH (FORCE)')
    assert all('DROP DATABASE "app_medica"' not in query for _, query in sql)


def test_corrupt_backup_is_rejected_before_any_database_operation(monkeypatch, tmp_path):
    module = tools_module(monkeypatch, tmp_path)
    tools = module.DatabaseTools()
    path = tmp_path / "corrupt.dump"
    path.write_bytes(b"corrupt")
    path.with_suffix(".dump.json").write_text(json.dumps({"format": "postgresql-custom", "sha256": "wrong"}))
    monkeypatch.setattr(tools, "sql", lambda *_: pytest.fail("No database must be touched"))
    with pytest.raises(ValueError):
        tools.restore_check(path)


def test_sql_errors_do_not_print_private_server_details(monkeypatch, tmp_path):
    module = tools_module(monkeypatch, tmp_path)
    monkeypatch.setattr(
        module.subprocess,
        "run",
        lambda *_args, **_kwargs: SimpleNamespace(returncode=1, stderr=b"PRIVATE-ROW PASSWORD", stdout=b""),
    )
    with pytest.raises(RuntimeError) as error:
        module.DatabaseTools().sql("postgres", "SELECT 1")
    assert "PRIVATE-ROW" not in str(error.value) and "PASSWORD" not in str(error.value)
