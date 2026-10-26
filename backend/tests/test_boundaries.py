from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from backend.core.settings import REPO_ROOT

SCRIPT = REPO_ROOT / "scripts" / "check_module_boundaries.py"


def test_repo_has_no_boundary_violations() -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(REPO_ROOT / "backend")], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_checker_catches_internal_import(tmp_path: Path) -> None:
    backend = tmp_path / "backend"
    (backend / "modules" / "a").mkdir(parents=True)
    (backend / "modules" / "b").mkdir(parents=True)
    (backend / "core").mkdir()
    (backend / "modules" / "a" / "service.py").write_text(
        "from backend.modules.b.models import Thing\n"
        "from backend.modules.b.service import BService\n"
    )
    (backend / "modules" / "b" / "router.py").write_text(
        "from ..a import schemas\nfrom ..a.models import X\n"
    )
    (backend / "core" / "seed.py").write_text("from backend.modules.a.service import x\n")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(backend)], capture_output=True, text=True
    )
    assert result.returncode == 1
    out = result.stdout
    assert (
        "modules/a/service.py: imports internals of module 'b' (backend.modules.b.models.Thing)"
        in out
    )
    assert "backend.modules.b.service.BService" not in out
    assert (
        "modules/b/router.py: imports internals of module 'a' (backend.modules.a.models.X)" in out
    )
    assert "backend.modules.a.schemas" not in out
    assert "core/seed.py: core must not import modules" in out
