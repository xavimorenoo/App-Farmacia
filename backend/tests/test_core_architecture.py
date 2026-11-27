import importlib.util
from pathlib import Path

import pytest


def checker():
    path = Path(__file__).resolve().parents[2] / "scripts" / "check_architecture.py"
    if not path.exists():
        path = Path("/verification-scripts/check_architecture.py")
    spec = importlib.util.spec_from_file_location("architecture_checker", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_repository_core_architecture_has_no_external_or_outward_imports():
    assert checker().violations(Path(__file__).resolve().parents[1] / "app") == []


@pytest.mark.parametrize(
    "layer,source",
    [
        ("domain", "import fastapi"),
        ("domain", "from pydantic import BaseModel"),
        ("domain", "from app.application import treatments"),
        ("domain", "from ..infrastructure import persistence"),
        ("application", "from app import api"),
        ("application", "from .. import repositories"),
        ("application", "from sqlalchemy.ext.asyncio import AsyncSession"),
        ("application", "import httpx"),
        ("application", "from importlib import import_module\nimport_module('app.infrastructure')"),
        ("domain", "__import__('httpx')"),
    ],
)
def test_architecture_rejects_absolute_relative_and_dynamic_bypasses(tmp_path, layer, source):
    for folder in ("domain", "application"):
        (tmp_path / folder).mkdir()
    (tmp_path / layer / "example.py").write_text(source, encoding="utf-8")
    assert checker().violations(tmp_path)


def test_architecture_accepts_relative_core_dependencies_and_standard_library(tmp_path):
    for folder in ("domain", "application"):
        (tmp_path / folder).mkdir()
    (tmp_path / "domain" / "example.py").write_text(
        "from dataclasses import dataclass\nfrom . import entities", encoding="utf-8"
    )
    (tmp_path / "application" / "example.py").write_text(
        "from ..domain import entities\nfrom . import ports", encoding="utf-8"
    )
    assert checker().violations(tmp_path) == []
