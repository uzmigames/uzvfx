"""`uzvfx publish`: what is in the catalogue is whole, has its own pictures, and stays when a later one fails."""

from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

import pytest

from tests.program import BRAZIER, change, report, run

FILES = ["abyssal-brazier-flame.uzvc", "preview.png", "sheet.png"]


def contents(folder: Path) -> dict[str, bytes]:
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob("*") if path.is_file()}


@pytest.fixture
def effect(tmp_path: Path) -> Path:
    folder = tmp_path / "effect"
    shutil.copytree(BRAZIER, folder)
    return folder


@pytest.fixture
def catalogue(tmp_path: Path) -> Path:
    folder = tmp_path / "VFX"
    folder.mkdir()
    return folder


def test_the_package_and_its_pictures_are_what_the_steps_by_hand_give(
    effect: Path, catalogue: Path, tmp_path: Path
) -> None:
    # A picture of an earlier state, which must not get into the catalogue.
    (effect / "preview").mkdir(exist_ok=True)
    (effect / "preview/poster.png").write_bytes((BRAZIER / "textures/noise.png").read_bytes())
    result = report("publish", effect, "--to", catalogue)
    place = catalogue / "Biomes" / "Abyssal Brazier Flame"
    assert Path(result["folder"]) == place and sorted(result["files"]) == FILES
    published = contents(catalogue)
    assert sorted(published) == [f"Biomes/Abyssal Brazier Flame/{name}" for name in FILES]

    report("preview", effect, "--out", effect / "preview")
    packed = report("pack", effect, "--out", tmp_path / "by_hand.uzvc")
    assert result["sha256"] == packed["sha256"]
    assert (place / "abyssal-brazier-flame.uzvc").read_bytes() == (tmp_path / "by_hand.uzvc").read_bytes()
    with zipfile.ZipFile(place / "abyssal-brazier-flame.uzvc") as package:
        assert package.read("preview/poster.png") == (place / "preview.png").read_bytes()
        assert package.read("preview/sheet.png") == (place / "sheet.png").read_bytes()
        assert json.loads(package.read("manifest.json"))["category"] == "Biomes"

    # From the single file the same comes out.
    assert report("publish", tmp_path / "by_hand.uzvc", "--to", catalogue)["sha256"] == result["sha256"]
    assert contents(catalogue) == published


def test_a_spell_is_kept_with_its_element(effect: Path, catalogue: Path) -> None:
    spell = {"id": "spells/spark", "name": "Spark", "category": "Spells", "group": "Lightning"}
    change(effect, "manifest.json", lambda content: content.update(spell))
    assert Path(report("publish", effect, "--to", catalogue)["folder"]) == catalogue / "Spells" / "Lightning" / "Spark"
    assert report("inspect", effect)["group"] == "Lightning"


def test_a_broken_effect_leaves_what_is_published(effect: Path, catalogue: Path) -> None:
    report("publish", effect, "--to", catalogue)
    published = contents(catalogue)
    # The format allows it, and it cannot be drawn.
    change(effect, "effect.json", lambda content: content["emitters"][1]["spawn"].update(rate=1000000))
    assert report("validate", effect)["errors"] == []
    error = report("publish", effect, "--to", catalogue, status=2)["errors"][0]
    assert "too much to simulate" in error["message"]
    change(effect, "effect.json", lambda content: content.pop("bounds"))
    assert report("publish", effect, "--to", catalogue, status=2)["errors"]
    assert contents(catalogue) == published


def test_a_catalogue_that_is_not_there_is_not_made(effect: Path, tmp_path: Path) -> None:
    result = run("publish", effect, "--to", tmp_path / "typo")
    assert result.returncode == 1 and "is not a folder" in result.stderr
    assert not (tmp_path / "typo").exists()
