"""Runs uzvfx.exe for the tests. `zig build gate` builds it first."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "zig-out" / "bin" / "uzvfx.exe"
BRAZIER = ROOT / "tests" / "fixtures" / "brazier"


def run(*arguments: str | Path) -> subprocess.CompletedProcess[str]:
    command = [str(PROGRAM), *map(str, arguments)]
    return subprocess.run(command, capture_output=True, encoding="utf-8", timeout=120, check=False)


def report(*arguments: str | Path, status: int = 0) -> dict[str, Any]:
    """The JSON report of an operation that must end with this exit status."""
    result = run(*arguments)
    assert result.returncode == status, result.stdout + result.stderr
    content: dict[str, Any] = json.loads(result.stdout)
    assert content["passed"] == (status == 0) and content["operation"] == arguments[0]
    return content
