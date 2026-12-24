"""The export around Unreal, with a stand-in for Unreal: what is left in the project, and what is said."""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
import export as exporter  # noqa: E402
import host  # noqa: E402

from tests.program import BRAZIER, PROGRAM, report  # noqa: E402

Json = dict[str, Any]
FOLDER = "/Game/VFX/Biomes/AbyssalBrazierFlame"
SYSTEM = f"{FOLDER}/NS_AbyssalBrazierFlame"
KINDS = ("textures", "meshes", "materials", "systems")


class Unreal:
    """Saves "new" as every asset, and gives back what `edit` makes of the plan."""

    def __init__(self, project: Path) -> None:
        self.project = project
        self.compile: Json | None = None
        self.edit: Callable[[Json], None] = lambda found: None
        self.errors: list[str] = []
        self.steps: list[str] = []

    def save(self, path: str) -> None:
        file = host.content_file(self.project, path)
        assert not file.exists(), "Unreal crashes when it finds the old file"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("new")

    def run(self, project: Path, script: Path, name: str, job: Json, gpu: bool = False) -> host.Outcome:
        assert project == self.project and script.exists()
        self.steps.append(name)
        log = project.parent / "log"
        log.write_text("")
        assert gpu == (name == "masters"), "only the whole editor compiles materials"
        if name == "masters":
            for master in job["masters"] if not self.errors else []:
                self.save(f"{job['folder']}/{master['name']}")
            answers = [{"name": master["name"], "errors": self.errors} for master in job["masters"]]
            return host.Outcome(0, 1, {"error": None, "masters": answers}, log)
        found = copy.deepcopy({kind: job[kind] for kind in KINDS})
        if name == "read":
            self.edit(found)
            return host.Outcome(0, 1, {"error": None, **found}, log)
        for asset in (asset for kind in KINDS for asset in found[kind]):
            self.save(f"{job['folder']}/{asset['name']}")
            if "skeletal" in asset:
                self.save(f"{job['folder']}/{asset['name']}_Skeleton")
        built = [{"compile": self.compile} for _ in found["systems"]]
        return host.Outcome(0, 1, {"error": None, "systems": built}, log)


@pytest.fixture
def unreal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Unreal:
    (tmp_path / "engine/Engine/Build").mkdir(parents=True)
    (tmp_path / "engine/Engine/Build/Build.version").write_text('{"MajorVersion": 5, "MinorVersion": 9}')
    (tmp_path / "Game.uproject").write_text("{}")
    fake = Unreal(tmp_path / "Game.uproject")
    monkeypatch.setattr(host, "ENGINE", tmp_path / "engine")
    monkeypatch.setattr(host, "run", fake.run)
    return fake


@pytest.fixture(scope="module")
def plan(tmp_path_factory: pytest.TempPathFactory) -> Json:
    file = tmp_path_factory.mktemp("plan") / "plan.json"
    report("check", BRAZIER, "--target", "niagara", "--plan", file)
    content: Json = json.loads(file.read_text("utf8"))
    return content


def export(unreal: Unreal, plan: Json) -> Json:
    return exporter.export(plan, unreal.project, BRAZIER, "/Game/VFX")


def old_system(unreal: Unreal) -> Path:
    file = host.content_file(unreal.project, SYSTEM)
    file.parent.mkdir(parents=True)
    file.write_text("old")
    return file


def test_a_good_export_takes_the_place_of_the_old_one(unreal: Unreal, plan: Json) -> None:
    file = old_system(unreal)
    made = export(unreal, plan)
    assert made["systems"] == [SYSTEM] and len(made["new_masters"]) == made["masters_in_project"] == len(
        plan["masters"]
    )
    assert file.read_text() == "new" and unreal.steps == ["masters", "build", "read"]
    # The masters are there now, and are not made again.
    again = export(unreal, plan)
    assert again == {**made, "new_masters": []}
    assert unreal.steps[3:] == ["build", "read"]
    assert not list((unreal.project.parent / "Saved").rglob("*.uasset")), "nothing old is left aside"


def test_the_body_comes_with_its_bones_and_its_cover_is_named(unreal: Unreal, plan: Json) -> None:
    """What lies over a character is a material that the game has to find. The bones are one more file to replace."""
    worn = copy.deepcopy(plan)
    worn["systems"][0]["over"] = plan["materials"][0]["name"]
    worn["meshes"][0]["skeletal"] = True
    unreal.edit = lambda found: found["meshes"][0].pop("triangles")
    made = export(unreal, worn)
    assert made["over"] == {SYSTEM: f"{FOLDER}/{plan['materials'][0]['name']}"}
    assert export(unreal, worn)["systems"] == [SYSTEM]


def lose_a_module(found: Json) -> None:
    found["systems"][0]["emitters"][0]["modules"].pop()


def another_number(found: Json) -> None:
    next(iter(found["materials"][0]["vectors"].values()))[0] += 1


def another_colour_space(found: Json) -> None:
    found["textures"][0]["srgb"] = not found["textures"][0]["srgb"]


def turned_mesh(found: Json) -> None:
    mesh = found["meshes"][0]
    mesh["min"], mesh["max"] = [0, -30, -30], [0, 30, 30]


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (lose_a_module, "emitters[0].modules"),
        (another_number, "MI_AbyssalBrazierFlame_Coals: vectors."),
        (another_colour_space, "T_AbyssalBrazierFlame_Noise: srgb"),
        (turned_mesh, "SM_AbyssalBrazierFlame_CoalBed: goes from [0, -30, -30]"),
    ],
)
def test_what_differs_from_the_plan_is_not_kept(
    unreal: Unreal, plan: Json, edit: Callable[[Json], None], message: str
) -> None:
    file = old_system(unreal)
    unreal.edit = edit
    with pytest.raises(exporter.ExportError) as caught:
        export(unreal, plan)
    assert len(caught.value.problems) == 1 and message in caught.value.problems[0]
    assert file.read_text() == "old"
    assert [f.name for f in file.parent.iterdir()] == [file.name], "nothing of the failed export stays"


def test_a_material_that_does_not_compile_stops_the_export(unreal: Unreal, plan: Json) -> None:
    file = old_system(unreal)
    unreal.errors = ["undeclared identifier"]
    with pytest.raises(exporter.ExportError, match=r"^M_UZV_.*: undeclared identifier$"):
        export(unreal, plan)
    assert file.read_text() == "old" and unreal.steps == ["masters"]


def test_what_does_not_compile_is_not_kept(unreal: Unreal, plan: Json) -> None:
    file = old_system(unreal)
    script = {"emitterName": "embers", "scriptName": "Usage::ParticleSpawnScript", "errorSummary": "unknown variable"}
    unreal.compile = {"bHasErrors": True, "scripts": [script]}
    with pytest.raises(exporter.ExportError) as caught:
        export(unreal, plan)
    assert caught.value.problems == ["NS_AbyssalBrazierFlame, embers, ParticleSpawnScript: unknown variable"]
    assert file.read_text() == "old"


def test_another_engine_than_that_of_the_plan_is_refused(unreal: Unreal, plan: Json) -> None:
    (host.ENGINE / "Engine/Build/Build.version").write_text('{"MajorVersion": 5, "MinorVersion": 7}')
    with pytest.raises(exporter.ExportError, match=r"the plan is for Unreal 5\.9"):
        export(unreal, plan)
    assert unreal.steps == []


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ([], "--engine: say where Unreal is"),
        (["--engine", "."], "is not a folder of Unreal"),
        (["--engine", ".", "--project", "effect.json"], "is not a .uproject"),
        (["--engine", ".", "--folder", "/Engine/VFX"], "must start with /Game/"),
    ],
)
def test_the_program_says_what_it_needs(tmp_path: Path, arguments: list[str], message: str) -> None:
    (tmp_path / "Game.uproject").write_text("{}")
    project = [] if "--project" in arguments else ["--project", "Game.uproject"]
    command = [str(PROGRAM), "export", str(BRAZIER), "--target", "niagara", *project, *arguments]
    environment = {name: value for name, value in os.environ.items() if name != "UZVFX_UNREAL"}
    result = subprocess.run(command, cwd=tmp_path, env=environment, capture_output=True, encoding="utf-8", check=False)
    assert result.returncode == 1 and message in result.stderr
    assert not (tmp_path / "Saved").exists()
