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
SYSTEM = "/Game/VFX/Biomes/AbyssalBrazierFlame/NS_AbyssalBrazierFlame"


class Unreal:
    """Saves "new" as every system, and gives back what `edit` makes of the plan."""

    def __init__(self, project: Path) -> None:
        self.project = project
        self.compile: Json | None = None
        self.edit: Callable[[list[Json]], None] = lambda systems: None
        self.steps: list[str] = []

    def run(self, project: Path, script: Path, name: str, job: Json) -> host.Outcome:
        assert project == self.project and script.exists()
        self.steps.append(name)
        log = project.parent / "log"
        log.write_text("")
        systems = copy.deepcopy(job["systems"])
        if name == "read":
            self.edit(systems)
            return host.Outcome(0, 1, {"error": None, "systems": systems}, log)
        for system in systems:
            file = host.content_file(project, f"{job['folder']}/{system['name']}")
            assert not file.exists(), "Unreal crashes when it finds the old file"
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("new")
        return host.Outcome(0, 1, {"error": None, "systems": [{"compile": self.compile} for _ in systems]}, log)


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


def old_system(unreal: Unreal) -> Path:
    file = host.content_file(unreal.project, SYSTEM)
    file.parent.mkdir(parents=True)
    file.write_text("old")
    return file


def test_a_good_export_takes_the_place_of_the_old_one(unreal: Unreal, plan: Json) -> None:
    file = old_system(unreal)
    assert exporter.export(plan, unreal.project, "/Game/VFX") == [SYSTEM]
    assert file.read_text() == "new" and unreal.steps == ["build", "read"]


def test_what_differs_from_the_plan_is_not_kept(unreal: Unreal, plan: Json) -> None:
    file = old_system(unreal)

    def lose(systems: list[Json]) -> None:
        systems[0]["emitters"][0]["modules"].pop()

    unreal.edit = lose
    with pytest.raises(exporter.ExportError) as caught:
        exporter.export(plan, unreal.project, "/Game/VFX")
    assert "emitters[0].modules" in caught.value.problems[0]
    assert file.read_text() == "old"


def test_what_does_not_compile_is_not_kept(unreal: Unreal, plan: Json) -> None:
    file = old_system(unreal)
    script = {"emitterName": "embers", "scriptName": "Usage::ParticleSpawnScript", "errorSummary": "unknown variable"}
    unreal.compile = {"bHasErrors": True, "scripts": [script]}
    with pytest.raises(exporter.ExportError) as caught:
        exporter.export(plan, unreal.project, "/Game/VFX")
    assert caught.value.problems == ["NS_AbyssalBrazierFlame, embers, ParticleSpawnScript: unknown variable"]
    assert file.read_text() == "old"


def test_another_engine_than_that_of_the_plan_is_refused(unreal: Unreal, plan: Json) -> None:
    (host.ENGINE / "Engine/Build/Build.version").write_text('{"MajorVersion": 5, "MinorVersion": 7}')
    with pytest.raises(exporter.ExportError, match=r"the plan is for Unreal 5\.9"):
        exporter.export(plan, unreal.project, "/Game/VFX")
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
