"""uzvfx.exe as a caller sees it: exit status, JSON report, files. `zig build gate` builds it first."""

from __future__ import annotations

import json
import struct
import subprocess
from pathlib import Path
from typing import Any

import pytest

PROGRAM = Path(__file__).resolve().parents[1] / "zig-out" / "bin" / "uzvfx.exe"
FRAMES = 6


def run(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(PROGRAM), *arguments], capture_output=True, encoding="utf-8", timeout=120, check=False)


def selftest(*arguments: str) -> dict[str, Any]:
    result = run("selftest", *arguments)
    assert result.returncode == 0, result.stdout + result.stderr
    report: dict[str, Any] = json.loads(result.stdout)
    assert report["passed"]
    return report


def test_selftest_draws_the_same_bytes_in_two_processes_without_debug_messages(tmp_path: Path) -> None:
    first = selftest("--validate", "--out", str(tmp_path / "first"))
    second = selftest("--no-cache", "--out", str(tmp_path / "second ção"))
    names = {check["name"] for check in first["checks"]}
    assert {"device", "scene", "debug layer", "blend cover", "blend distort"} <= names
    assert second["shaders"]["cached"] == 0
    assert first["frames_xxh64"] == second["frames_xxh64"]
    assert len(set(first["frames_xxh64"])) == FRAMES
    for i in range(FRAMES):
        data = (tmp_path / "first" / f"frame_{i}.png").read_bytes()
        assert data == (tmp_path / "second ção" / f"frame_{i}.png").read_bytes()
        assert data.startswith(b"\x89PNG") and struct.unpack(">II", data[16:24]) == (640, 640)
    assert "debug layer: 0 message(s)" in (tmp_path / "first" / "selftest.log").read_text(encoding="utf-8")


@pytest.mark.parametrize("arguments", [(), ("nope",), ("selftest", "--nope"), ("selftest", "--out")])
def test_invalid_input_is_status_1_with_the_reason_and_the_usage(arguments: tuple[str, ...]) -> None:
    result = run(*arguments)
    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr.startswith("uzvfx: ") and "Exit status" in result.stderr


def test_help_is_status_0() -> None:
    result = run("--help")
    assert result.returncode == 0 and "selftest" in result.stdout
