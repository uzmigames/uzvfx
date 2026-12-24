"""Plays an exported effect in the review scene of Unreal and photographs it. Host side.

    python review.py PLAN.json PROJECT.uproject --files FOLDER --shots SHOTS.json --pictures FOLDER
                     [--folder /Game/VFX] [--engine FOLDER]

`uzvfx review --target niagara` starts it and judges the pictures (src/niagara/review.cpp). SHOTS.json says what to take
and when; see `Shots` there and scene.py. Writes one JSON object: passed, problems, warnings and active.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import host
from export import arguments, faults, finish, mark_of, step
from plan import Json

LINE = re.compile(r"\]\s*(Log\w+: (?:Warning|Error): .*)")


def complaints(log: str, folder: str) -> list[str]:
    """What the engine says about the assets of the effect."""
    lines = (match[1] for line in log.splitlines() if (match := LINE.search(line)))
    return sorted({line for line in lines if folder in line})


def review(plan: Json, project: Path, files: Path, folder: str, shots: Json, pictures: Path) -> Json:
    place = f"{folder.rstrip('/')}/{plan['folder']}"
    over = {None: None} | {s["over"]: f"{place}/{s['over']}" for s in plan["systems"] if "over" in s}
    systems = [{**s, "path": f"{place}/{s['name']}", "over": over[s["over"]]} for s in shots["systems"]]
    body = shots["body"] and {part: f"{place}/{name}" for part, name in shots["body"].items()}
    targets = {emitter["properties"]["simTarget"] for system in plan["systems"] for emitter in system["emitters"]}
    job = {**shots, **mark_of(plan, files), "systems": systems, "body": body, "pictures": pictures.resolve().as_posix()}
    job["on_gpu"] = "GPUComputeSim" in targets
    answer = step("review", project, job)
    problems = answer["problems"]
    for path, state in answer.get("compile", {}).items():
        problems += faults(path.rsplit("/", 1)[-1], {"compile": state})
    log = project.resolve().parent / "Saved" / "uzvfx" / "review.log"
    return {
        "passed": not problems,
        "problems": problems,
        "warnings": complaints(log.read_text("utf8", "replace"), place),
        "active": answer.get("active", []),
    }


def main() -> int:
    parser = arguments("Photographs an exported effect in the review scene")
    parser.add_argument("--shots", type=Path, required=True)
    parser.add_argument("--pictures", type=Path, required=True)
    chosen = parser.parse_args()
    host.ENGINE = chosen.engine
    shots = json.loads(chosen.shots.read_text("utf8"))
    return finish(
        lambda plan: review(plan, chosen.project, chosen.files, chosen.folder, shots, chosen.pictures), chosen.plan
    )


if __name__ == "__main__":
    sys.exit(main())
