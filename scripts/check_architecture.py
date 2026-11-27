"""Check core dependency direction without importing application code or settings."""

import ast
from importlib.util import resolve_name
from pathlib import Path
import sys


def violations(app_root: Path) -> list[str]:
    errors = []
    for layer, allowed in (
        ("domain", ("app.domain",)),
        ("application", ("app.domain", "app.application")),
    ):
        folder = app_root / layer
        if not folder.is_dir():
            errors.append(f"Missing core layer: {layer}")
            continue
        for path in sorted(folder.rglob("*.py")):
            package = ".".join(("app", *path.relative_to(app_root).parts[:-1]))
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                imports = []
                if isinstance(node, ast.Import):
                    imports = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    try:
                        base = resolve_name("." * node.level + (node.module or ""), package)
                    except (ValueError, ImportError):
                        base = "invalid-relative-import"
                    imports = [f"{base}.{alias.name}" for alias in node.names]
                elif isinstance(node, ast.Call):
                    name = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
                    if name in {"__import__", "import_module"}:
                        errors.append(
                            f"{path.relative_to(app_root)}:{node.lineno}: dynamic imports are not allowed in core"
                        )
                for target in imports:
                    standard = target.split(".")[0] in sys.stdlib_module_names
                    internal = any(target == prefix or target.startswith(prefix + ".") for prefix in allowed)
                    if not standard and not internal:
                        errors.append(f"{path.relative_to(app_root)}:{node.lineno}: forbidden dependency {target}")
    return errors


def main() -> int:
    errors = violations(Path(__file__).resolve().parents[1] / "backend" / "app")
    if errors:
        print("\n".join(errors))
        return 1
    print("Core architecture: domain -> standard library/domain; application -> standard library/domain/application.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
