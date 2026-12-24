"""Builds the systems of a plan inside an Unreal project, and says whether they are what the plan asks for. Host side.

    python export.py PLAN.json PROJECT.uproject --files FOLDER [--folder /Game/VFX] [--engine FOLDER]

`uzvfx export` starts it, with the files of the package in FOLDER. Writes one JSON object: passed, problems, systems,
over (by system the material that the game puts over the character), new_masters and masters_in_project, because each
master is one more set of shaders that the game compiles and loads. An export that fails leaves the systems, materials,
textures and meshes that were there.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path
from typing import Any

import host
from plan import Json, PlanError, differences, recipe

# Far below what is seen, and above what Unreal loses when it packs a mesh. Centimetres, and a share of the size.
MESH_MARGIN, MESH_SHARE = 0.01, 0.0001
WITH_GPU = {"masters": "masters.py", "review": "scene.py"}  # the steps in the whole editor, and their scripts
TAG = "UzVFX"  # of an exported system: from which state of the effect it was made


class ExportError(RuntimeError):
    def __init__(self, problems: list[str]) -> None:
        super().__init__(problems[0])
        self.problems = problems


def catalogue_of(engine: str) -> Json:
    file = host.HERE / "catalogue" / f"ue-{engine}.json"
    if not file.exists():
        raise ExportError([f"no catalogue of Unreal {engine}: make one with make_catalogue.py"])
    content: Json = json.loads(file.read_text("utf8"))
    return content


def mark_of(plan: Json, files: Path) -> Json:
    """The tag for the systems of a plan: another one when anything of the effect is another."""
    text = hashlib.sha256(json.dumps(plan, sort_keys=True).encode())
    for asset in (*plan["textures"], *plan["meshes"]):
        text.update((files / asset["file"]).read_bytes())
    return {"tag": TAG, "mark": text.hexdigest()}


def step(name: str, project: Path, job: Json) -> Json:
    if name in WITH_GPU:
        outcome = host.run(project, host.HERE / WITH_GPU[name], name, job, gpu=True)
    else:
        outcome = host.run(project, host.HERE / "systems.py", name, {**job, "step": name})
    if outcome.ok and outcome.answer is not None:
        return outcome.answer
    if outcome.answer is not None:
        reason = str(outcome.answer["error"]).strip().splitlines()[-1]
    elif outcome.exit_code is None:
        reason = "it took too long and was stopped"
    else:
        reason = f"it {'crashed' if outcome.crashed else 'ended'} with status {outcome.exit_code} and without an answer"
    raise ExportError([f"Unreal, {name}: {reason} (log: {outcome.log})"])


def faults(name: str, answer: Json) -> list[str]:
    """The errors of Niagara's compiler. About a system with an emitter on the GPU it says nothing without a GPU."""
    state = answer["compile"]
    if not state or not state["bHasErrors"]:
        return []
    return [
        f"{name}, {script['emitterName']}, {script['scriptName'].rsplit('::', 1)[-1]}: {script['errorSummary']}"
        for script in state["scripts"]
        if script["errorSummary"]
    ] or [f"{name}: it does not compile"]


def make_masters(project: Path, wanted: Json) -> list[str]:
    """Those that the project does not have, and their names. A name comes from the content, so none is made anew."""
    folder = wanted["folder"]
    lacking = [m for m in wanted["masters"] if not host.content_file(project, f"{folder}/{m['name']}").exists()]
    if not lacking:
        return []
    answer = step("masters", project, {"folder": folder, "masters": lacking})
    if problems := [f"{m['name']}: {m['errors'][0].strip()}" for m in answer["masters"] if m["errors"]]:
        raise ExportError(problems)
    return [m["name"] for m in lacking]


def mesh_faults(wanted: Json, found: Json) -> list[str]:
    """Apart from `differences`, because Unreal rounds positions."""
    # Unreal does not say how many triangles a skeletal mesh has.
    counts = [key for key in ("materials", "triangles") if key in found and found[key] != wanted[key]]
    out = [f"{found[key]} {key} and not {wanted[key]}" for key in counts]
    size = max(b - a for a, b in zip(wanted["min"], wanted["max"], strict=True))
    margin = max(MESH_MARGIN, MESH_SHARE * size)
    corners = [(wanted[key], found[key]) for key in ("min", "max")]
    if any(abs(a - b) > margin for one, other in corners for a, b in zip(one, other, strict=True)):
        out.append(f"goes from {found['min']} to {found['max']} and not from {wanted['min']} to {wanted['max']}")
    return [f"{wanted['name']}: {text}" for text in out]


def export(plan: Json, project: Path, files: Path, folder: str) -> Json:
    """The part of the report about what was made, or an ExportError. `files`: where those of the package are."""
    version = json.loads((host.ENGINE / "Engine/Build/Build.version").read_text("utf8"))
    engine = f"{version['MajorVersion']}.{version['MinorVersion']}"
    if engine != plan["engine"]:
        raise ExportError([f"the plan is for Unreal {plan['engine']}, and {host.ENGINE} is {engine}"])
    job = {**recipe(plan, catalogue_of(plan["engine"]), folder.rstrip("/")), "files": files.resolve().as_posix()}
    job |= mark_of(plan, files)
    masters = job.pop("masters")
    made_masters = make_masters(project, masters)
    kinds = ("textures", "meshes", "materials", "systems")
    names = [asset["name"] for kind in kinds for asset in job[kind]]
    names += [f"{mesh['name']}_Skeleton" for mesh in job["meshes"] if "skeletal" in mesh]
    with ExitStack() as old:
        for name in names:
            old.enter_context(host.replacing(project, f"{job['folder']}/{name}"))
        built = step("build", project, job)["systems"]
        problems = [f for made, answer in zip(job["systems"], built, strict=True) for f in faults(made["name"], answer)]
        read = step("read", project, job)
        for kind in kinds:
            for wanted, found in zip(job[kind], read[kind], strict=True):
                if kind == "meshes":
                    problems += mesh_faults(wanted, found)
                else:
                    problems += [f"{wanted['name']}: {text}" for text in differences(wanted, found)]
        if problems:
            raise ExportError(problems)
    return {
        "systems": [f"{job['folder']}/{system['name']}" for system in job["systems"]],
        "over": job["over"],
        "new_masters": made_masters,
        "masters_in_project": len(list(host.content_file(project, masters["folder"]).with_suffix("").glob("*.uasset"))),
    }


def arguments(description: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("plan", type=Path)
    parser.add_argument("project", type=Path)
    parser.add_argument("--files", type=Path, required=True)
    parser.add_argument("--folder", default="/Game/VFX")
    parser.add_argument("--engine", type=Path, default=host.ENGINE)
    return parser


def finish(action: Callable[[Json], Json], plan: Path) -> int:
    """Writes the report of `action`, which gets the plan, and returns the exit status."""
    report: dict[str, Any] = {"passed": True, "problems": []}
    try:
        report |= action(json.loads(plan.read_text("utf8")))
    except (ExportError, PlanError, OSError, ValueError) as error:
        report["passed"] = False
        report["problems"] = error.problems if isinstance(error, ExportError) else [str(error)]
    print(json.dumps(report, indent=1))
    return 0 if report["passed"] else 2


def main() -> int:
    chosen = arguments("Exports a build plan of uzvfx to an Unreal project").parse_args()
    host.ENGINE = chosen.engine
    return finish(lambda plan: export(plan, chosen.project, chosen.files, chosen.folder), chosen.plan)


if __name__ == "__main__":
    sys.exit(main())
