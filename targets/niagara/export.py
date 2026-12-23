"""Builds the systems of a plan inside an Unreal project, and says whether they are what the plan asks for. Host side.

    python export.py PLAN.json PROJECT.uproject [--folder /Game/VFX] [--engine FOLDER]

`uzvfx export` starts it. Writes one JSON object: passed, problems, systems. An export that fails leaves the systems
that were there.
"""

from __future__ import annotations

import argparse
import json
import sys
from contextlib import ExitStack
from pathlib import Path
from typing import Any

import host
from plan import Json, PlanError, differences, recipe

SCRIPT = host.HERE / "systems.py"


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


def step(name: str, project: Path, folder: str, systems: list[Json]) -> list[Json]:
    outcome = host.run(project, SCRIPT, name, {"step": name, "folder": folder, "systems": systems})
    if outcome.ok and outcome.answer is not None:
        answers: list[Json] = outcome.answer["systems"]
        return answers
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


def export(plan: Json, project: Path, folder: str) -> list[str]:
    """The paths of the systems, or an ExportError."""
    version = json.loads((host.ENGINE / "Engine/Build/Build.version").read_text("utf8"))
    engine = f"{version['MajorVersion']}.{version['MinorVersion']}"
    if engine != plan["engine"]:
        raise ExportError([f"the plan is for Unreal {plan['engine']}, and {host.ENGINE} is {engine}"])
    systems = recipe(plan, catalogue_of(plan["engine"]))
    place = f"{folder.rstrip('/')}/{plan['folder']}"
    paths = [f"{place}/{system['name']}" for system in systems]
    with ExitStack() as old:
        for path in paths:
            old.enter_context(host.replacing(project, path))
        built = step("build", project, place, systems)
        problems = [f for made, answer in zip(systems, built, strict=True) for f in faults(made["name"], answer)]
        for wanted, found in zip(systems, step("read", project, place, systems), strict=True):
            problems += [f"{wanted['name']}: {text}" for text in differences(wanted, found)]
        if problems:
            raise ExportError(problems)
    return paths


def main() -> int:
    parser = argparse.ArgumentParser(description="Exports a build plan of uzvfx to an Unreal project")
    parser.add_argument("plan", type=Path)
    parser.add_argument("project", type=Path)
    parser.add_argument("--folder", default="/Game/VFX")
    parser.add_argument("--engine", type=Path, default=host.ENGINE)
    chosen = parser.parse_args()
    host.ENGINE = chosen.engine
    report: dict[str, Any] = {"passed": True, "problems": [], "systems": []}
    try:
        report["systems"] = export(json.loads(chosen.plan.read_text("utf8")), chosen.project, chosen.folder)
    except (ExportError, PlanError, OSError, ValueError) as error:
        report["passed"] = False
        report["problems"] = error.problems if isinstance(error, ExportError) else [str(error)]
    print(json.dumps(report, indent=1))
    return 0 if report["passed"] else 2


if __name__ == "__main__":
    sys.exit(main())
