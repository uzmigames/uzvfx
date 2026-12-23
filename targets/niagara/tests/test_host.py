"""`host.replacing` with plain files, without Unreal: which content is at the path of the asset afterwards."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import host

PACKAGE = "/Game/VFX/NS_Fire"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / "Content/VFX").mkdir(parents=True)
    return tmp_path / "Game.uproject"


def aside(project: Path) -> Path:
    return project.parent / "Saved/uzvfx/replaced/VFX/NS_Fire.uasset"


def export(project: Path, content: str | None, fails: bool = False) -> None:
    with host.replacing(project, PACKAGE):
        target = host.content_file(project, PACKAGE)
        assert not target.exists(), "Unreal crashes when it finds the old file"
        if content is not None:
            target.write_text(content)
        if fails:
            raise RuntimeError("on purpose")


@pytest.mark.parametrize("saved_before_it_was_killed", [False, True])
def test_the_old_asset_survives_a_killed_export_and_then_a_failed_one(
    project: Path, saved_before_it_was_killed: bool
) -> None:
    target = host.content_file(project, PACKAGE)
    aside(project).parent.mkdir(parents=True)
    aside(project).write_text("old")
    if saved_before_it_was_killed:
        target.write_text("unfinished")
    with pytest.raises(RuntimeError, match="on purpose"):
        export(project, "new", fails=True)
    assert target.read_text() == "old"
    assert not aside(project).exists()


def test_a_good_export_takes_the_place_and_a_build_without_an_asset_does_not(project: Path) -> None:
    target = host.content_file(project, PACKAGE)
    export(project, "first")
    export(project, "second")
    assert target.read_text() == "second" and not aside(project).exists()
    with pytest.raises(FileNotFoundError):
        export(project, None)
    assert target.read_text() == "second"
