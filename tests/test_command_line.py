"""uzvfx.exe as a caller sees it: exit status, JSON report, files."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from tests.program import report, run

FRAMES = 6


def test_selftest_draws_the_same_bytes_in_two_processes_without_debug_messages(tmp_path: Path) -> None:
    first = report("selftest", "--validate", "--out", tmp_path / "first")
    second = report("selftest", "--no-cache", "--out", tmp_path / "second ção")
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


@pytest.mark.parametrize(
    ("arguments", "reason"),
    [
        ((), "an operation is needed"),
        (("nope",), "unknown operation 'nope'"),
        (("selftest", "--nope"), "unexpected '--nope'"),
        (("selftest", "--out"), "'--out' needs a value"),
        (("check", "tests/fixtures/brazier", "--target"), "'--target' needs a value"),
        (("selftest", "--validate", "--validate"), "given twice"),
        (("validate",), "'input' is missing"),
        (("validate", "a", "b"), "unexpected 'b'"),
        (("validate", "none.uzvc"), "none.uzvc: not a readable file"),
        (("validate", "README.md"), "neither a folder nor a .uzvc file"),
        (("pack", "tests/fixtures/brazier"), "'out' is missing"),
        (("pack", "tests/fixtures/brazier", "--out", "a.zip"), "must end in .uzvc"),
        (("pack", "none", "--out", "a.uzvc"), "none: not a folder"),
        (("unpack", "tests/fixtures/brazier", "--out", "a"), "already a folder"),
        (("preview", "none", "--out", "a"), "none: neither a folder nor a .uzvc file"),
        (("preview", "tests/fixtures/brazier"), "'out' is missing"),
        (("preview", "tests/fixtures/brazier", "--out", "README.md"), "README.md: not a folder"),
        (("generate", "none.json", "--out", "a.png"), "none.json: not a readable file"),
        (("generate", "none.json", "--out", "a.jpg"), "must end in .png"),
    ],
)
def test_invalid_input_is_status_1_with_the_reason_and_the_usage(arguments: tuple[str, ...], reason: str) -> None:
    result = run(*arguments)
    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr.startswith("uzvfx") and reason in result.stderr and "uzvfx " in result.stderr.split("\n\n")[1]


def test_help_lists_every_operation() -> None:
    result = run("--help")
    assert result.returncode == 0
    assert all(
        f"  uzvfx {name} " in result.stdout
        for name in ("validate", "pack", "unpack", "inspect", "generate", "preview", "review", "publish", "selftest")
    )
