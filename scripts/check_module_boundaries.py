#!/usr/bin/env python3
"""Fail if a module imports another module's internals, or if core imports any module.

Rules (see CLAUDE.md "Module boundaries"):
- backend/modules/<a>/** may import backend.core.* and backend.modules.<b>.{service,schemas} only.
- backend/core/** may never import backend.modules.*.
- backend/main.py, backend/cli.py, backend/modules/registry.py, migrations and tests are
  composition roots and may import anything.

Usage: python scripts/check_module_boundaries.py [backend_dir]
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ALLOWED_PUBLIC = {"service", "schemas"}


def owner_of(rel_parts: tuple[str, ...]) -> str | None:
    """'core' for backend/core/*, module name for backend/modules/<name>/*, else None."""
    if len(rel_parts) >= 2 and rel_parts[0] == "core":
        return "core"
    if len(rel_parts) >= 3 and rel_parts[0] == "modules":
        return rel_parts[1]
    return None


def absolute_targets(node: ast.AST, package: str) -> list[str]:
    """Resolve Import/ImportFrom nodes to absolute dotted names (handles relative imports)."""
    targets: list[str] = []
    if isinstance(node, ast.Import):
        targets.extend(alias.name for alias in node.names)
    elif isinstance(node, ast.ImportFrom):
        if node.level:
            base_parts = package.split(".")
            base = ".".join(base_parts[: len(base_parts) - node.level + 1])
            module = f"{base}.{node.module}" if node.module else base
        else:
            module = node.module or ""
        for alias in node.names:
            targets.append(f"{module}.{alias.name}" if module else alias.name)
    return targets


def check(backend_dir: Path) -> list[str]:
    violations: list[str] = []
    for path in sorted(backend_dir.rglob("*.py")):
        rel = path.relative_to(backend_dir)
        parts = rel.parts
        if (
            "tests" in parts
            or parts[0] in {"migrations"}
            or rel.name in {"registry.py", "main.py", "cli.py"}
        ):
            continue
        owner = owner_of(parts)
        if owner is None:
            continue
        # relative imports resolve against the *package* the file lives in
        pkg_of_file = "backend." + ".".join(parts[:-1]) if parts[:-1] else "backend"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Import | ast.ImportFrom):
                continue
            for target in absolute_targets(node, pkg_of_file):
                tparts = target.split(".")
                if tparts[:2] != ["backend", "modules"]:
                    continue
                if owner == "core":
                    violations.append(f"{rel}: core must not import modules ({target})")
                    continue
                if len(tparts) < 3:
                    violations.append(f"{rel}: bare import of backend.modules ({target})")
                    continue
                other = tparts[2]
                if other == owner:
                    continue
                if other == "registry":
                    violations.append(f"{rel}: modules must not import the registry ({target})")
                    continue
                public = tparts[3] if len(tparts) > 3 else None
                if public not in ALLOWED_PUBLIC:
                    violations.append(
                        f"{rel}: imports internals of module '{other}' ({target}); "
                        f"only {sorted(ALLOWED_PUBLIC)} are public"
                    )
    return violations


def main(argv: list[str]) -> int:
    backend_dir = (
        Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parents[1] / "backend"
    )
    problems = check(backend_dir)
    if problems:
        print("Module boundary violations:")
        for p in problems:
            print(f"  - {p}")
        return 1
    print(f"module boundaries OK ({backend_dir})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
