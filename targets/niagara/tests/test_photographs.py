"""The review in Unreal, with a stand-in for Unreal: what is asked for, and what is made of the answers."""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
import host  # noqa: E402
from export import mark_of  # noqa: E402
from review import review  # noqa: E402

Json = dict[str, Any]
SHADERS = HERE.parents[1] / "shaders" / "review"
PLAN: Json = {"folder": "Attacks/Slash", "textures": [{"file": "a.png"}], "meshes": [], "systems": []}
SHOTS: Json = {
    "systems": [{"name": "NS_Slash", "over": None, "starts": 0, "stops": None}],
    "given": {},
    "body": None,
    "frames": [0, 15],
    "ends": 90,
}
SYSTEM = "/Game/VFX/Attacks/Slash/NS_Slash"


class Unreal:
    def __init__(self) -> None:
        self.answer: Json = {"error": None, "problems": [], "active": [], "compile": {SYSTEM: {"bHasErrors": False}}}
        self.log = ""
        self.jobs: list[Json] = []

    def run(self, project: Path, script: Path, name: str, job: Json, gpu: bool = False) -> host.Outcome:
        assert gpu and name == "review" and script.name == "scene.py" and script.exists()
        self.jobs.append(job)
        log = project.parent / "Saved" / "uzvfx" / "review.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(self.log, "utf8")
        return host.Outcome(0, 1, self.answer, log)


@pytest.fixture
def unreal(monkeypatch: pytest.MonkeyPatch) -> Unreal:
    fake = Unreal()
    monkeypatch.setattr(host, "run", fake.run)
    return fake


def take(folder: Path) -> Json:
    (folder / "a.png").write_bytes(b"pixels")
    return review(PLAN, folder / "Game.uproject", folder, "/Game/VFX/", SHOTS, folder / "pictures")


def test_the_job_says_where_the_systems_are_and_of_which_state(unreal: Unreal, tmp_path: Path) -> None:
    assert take(tmp_path) == {"passed": True, "problems": [], "warnings": [], "active": []}
    job = unreal.jobs[0]
    assert job["systems"] == [{**SHOTS["systems"][0], "path": SYSTEM}] and job["body"] is None
    assert job["frames"] == [0, 15] and Path(job["pictures"]) == tmp_path / "pictures"
    assert {"tag": job["tag"], "mark": job["mark"]} == mark_of(PLAN, tmp_path)


def test_the_job_says_what_stands_there_and_what_lies_over_it(unreal: Unreal, tmp_path: Path) -> None:
    folder = SYSTEM.rsplit("/", 1)[0]
    plan = {**PLAN, "systems": [{"name": "NS_Slash", "over": "MI_Slash_Over", "emitters": []}]}
    shots = {
        **SHOTS,
        "systems": [{**SHOTS["systems"][0], "over": "MI_Slash_Over"}],
        "body": {"mesh": "SM_Slash_Ghoul", "material": "MI_Slash_Body"},
    }
    (tmp_path / "a.png").write_bytes(b"pixels")
    review(plan, tmp_path / "Game.uproject", tmp_path, "/Game/VFX", shots, tmp_path / "pictures")
    job = unreal.jobs[0]
    assert job["systems"][0]["over"] == f"{folder}/MI_Slash_Over"
    assert job["body"] == {"mesh": f"{folder}/SM_Slash_Ghoul", "material": f"{folder}/MI_Slash_Body"}


def test_the_job_says_whether_a_picture_can_be_the_same_twice(
    unreal: Unreal, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    emitters = [{"properties": {"simTarget": target}} for target in ("CPUSim", "GPUComputeSim")]
    for alive, expected in ((emitters[:1], False), (emitters, True)):
        monkeypatch.setitem(PLAN, "systems", [{"emitters": alive}])
        take(tmp_path)
        assert unreal.jobs[-1]["on_gpu"] == expected


def test_what_unreal_finds_is_told(unreal: Unreal, tmp_path: Path) -> None:
    script = {"emitterName": "embers", "scriptName": "Usage::ParticleSpawnScript", "errorSummary": "unknown variable"}
    unreal.answer |= {"active": [SYSTEM], "compile": {SYSTEM: {"bHasErrors": True, "scripts": [script]}}}
    unreal.log = f"""[2026.12.23-20.00.00:000][  1]LogNiagara: Warning: {SYSTEM}: too many particles
[2026.12.23-20.00.00:001][  2]LogNiagara: Warning: {SYSTEM}: too many particles
[2026.12.23-20.00.00:002][  2]LogNiagara: Display: {SYSTEM} is ready
[2026.12.23-20.00.00:003][  2]LogTexture: Warning: /Game/Other/T_Stone has no mips
"""
    found = take(tmp_path)
    assert found["problems"] == ["NS_Slash, embers, ParticleSpawnScript: unknown variable"] and not found["passed"]
    assert found["warnings"] == [f"LogNiagara: Warning: {SYSTEM}: too many particles"]
    assert found["active"] == [SYSTEM]


def test_an_effect_that_is_not_there_has_no_pictures(unreal: Unreal, tmp_path: Path) -> None:
    unreal.answer = {"error": None, "problems": [f"{SYSTEM} is not in the project; export the effect first"]}
    found = take(tmp_path)
    assert not found["passed"] and found["problems"] == unreal.answer["problems"]


def test_the_mark_follows_the_effect(tmp_path: Path) -> None:
    (tmp_path / "a.png").write_bytes(b"pixels")
    first = mark_of(PLAN, tmp_path)
    assert first == mark_of(json.loads(json.dumps(PLAN)), tmp_path)
    assert first != mark_of({**PLAN, "folder": "Attacks/Cut"}, tmp_path)
    (tmp_path / "a.png").write_bytes(b"others")
    assert first != mark_of(PLAN, tmp_path)


def numbers(text: str) -> list[float]:
    return [float(number) for number in re.findall(r"-?\d+(?:\.\d+)?", text)]


def constant(name: str) -> list[float]:
    """The numbers of a constant of scene.py, which only Unreal can import."""
    tree = ast.parse((HERE / "scene.py").read_text("utf8"))
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        names, value = node.targets[0], node.value
        pairs = (
            zip(names.elts, value.elts, strict=True)
            if isinstance(names, ast.Tuple) and isinstance(value, ast.Tuple)
            else [(names, value)]
        )
        for target, given in pairs:
            if isinstance(target, ast.Name) and target.id == name:
                return numbers(ast.unparse(given))
    raise AssertionError(f"scene.py has no {name}")


def test_the_scene_in_unreal_is_that_of_our_renderer() -> None:
    scene = (SHADERS / "scene.hlsl").read_text("utf8")
    outline = re.search(r"kFigure\[kRings \+ 1\] = \{[^\n]*\n(.*?)\};", scene, re.DOTALL)
    assert outline and numbers(outline[1].replace("float2", "")) == constant("FIGURE")
    assert re.search(r"kSides = (\d+)", scene)[1] == str(int(constant("SIDES")[0]))  # type: ignore[index]
    # The light of the review scene is what a frame has before the window changes it.
    frame = (SHADERS.parents[1] / "src/render/renderer.cpp").read_text("utf8")
    for name, field in (("SKY_UP", "sky"), ("SKY_DOWN", "ground"), ("SUN", "key"), ("TOWARDS_SUN", "toKey")):
        given = re.search(rf"^    Vec3 {field}(.*);", frame, re.MULTILINE)
        assert given and numbers(given[1].replace("f", ""))[: len(constant(name))] == constant(name), name
    # The floor: the same statements, but for the names of the places.
    floor = re.search(r"albedo = i\.position\.x.*?frame\.figure\.xy\)\)\);", scene, re.DOTALL)
    assert floor
    ours = re.sub(r"\s*//[^\n]*", "", floor[0]).replace("i.position", "at").replace("frame.figure", "figure")
    theirs = ast.literal_eval(
        next(
            ast.unparse(node.value)
            for node in ast.parse((HERE / "scene.py").read_text("utf8")).body
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "FLOOR"
        )
    )
    theirs = theirs.replace("float albedo", "albedo").replace("return albedo *", "albedo *=")
    assert re.sub(r"\s+", "", ours) == re.sub(r"\s+", "", theirs)
