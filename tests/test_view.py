"""`uzvfx-view --screenshot`: what the window shows, without a window."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests.program import BRAZIER, PROGRAM, Picture, report


def picture(out: Path, *arguments: str | Path, status: int = 0) -> Picture:
    command = [str(PROGRAM.with_name("uzvfx-view.exe")), *map(str, arguments), "--screenshot", str(out), "--validate"]
    result = subprocess.run(command, capture_output=True, encoding="utf-8", timeout=120, check=False)
    # Any message of the debug layer fails.
    assert result.returncode == status, result.stderr
    return Picture(out)


def lightest(shown: Picture, left: float, right: float, top: float, bottom: float) -> int:
    steps = [i / 20 for i in range(21)]
    return max(max(shown.at(left + (right - left) * x, top + (bottom - top) * y)) for x in steps for y in steps)


def test_the_effect_fills_the_picture(tmp_path: Path) -> None:
    shown = picture(tmp_path / "a.png", BRAZIER, "--size", "640x360", "--time", "1.5")
    assert (shown.width, shown.height) == (640, 360)
    assert lightest(shown, 0.4, 0.6, 0.2, 0.7) > 240  # the flame
    assert lightest(shown, 0, 0.1, 0, 0.2) < 90  # and the night around it
    picture(tmp_path / "b.png", BRAZIER, "--size", "640x360", "--time", "1.5", "--set", "day", "--camera", "game")
    assert (tmp_path / "a.png").read_bytes() != (tmp_path / "b.png").read_bytes()


def test_every_effect_of_a_folder_has_its_own_picture(tmp_path: Path) -> None:
    """The small pictures are drawn one after the other on one device: each has the flame, not only the first."""
    folder = tmp_path / "effects"
    folder.mkdir()
    for name in ("a", "b", "c"):
        report("pack", BRAZIER, "--out", folder / f"{name}.uzvc")
    shown = picture(tmp_path / "all.png", folder, "--size", "1280x720", "--time", "1.5", "--panels")
    rows = [lightest(shown, 16 / 1280, 94 / 1280, top / 720, (top + 44) / 720) for top in (71, 128, 185)]
    assert min(rows) > 230 and max(rows) - min(rows) < 12, rows


@pytest.mark.parametrize("wrong", [["none.uzvc"], ["--set", "dusk"], ["--size", "10x10"], ["--what"]])
def test_a_wrong_command_is_refused(tmp_path: Path, wrong: list[str]) -> None:
    command = [str(PROGRAM.with_name("uzvfx-view.exe")), *wrong, "--screenshot", str(tmp_path / "no.png")]
    result = subprocess.run(command, capture_output=True, encoding="utf-8", timeout=60, check=False)
    assert result.returncode == 1 and result.stderr and not (tmp_path / "no.png").exists()
