"""Does `uzvfx review` see what is wrong with an effect in Unreal? Breaks the exported effect and reviews the good one.

    python -B -m targets.niagara.tests.review_proof PROJECT.uproject [--evidence FOLDER] [case ...]

Not part of the gate: it needs Unreal with a GPU, and some minutes for each case.

A defect is a change of the effect. What it makes is exported with the mark of the good effect, as if the exporter or
the engine had made the mistake; so only the pictures and the state of the system can tell. The good effects come last
and stay in the project.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "targets" / "niagara")]
import export as exporter  # noqa: E402
import host  # noqa: E402

from tests.fixtures import lit, variety  # noqa: E402
from tests.program import BRAZIER, change, run  # noqa: E402

WORK = ROOT / "zig-out" / "review-proof"
Json = dict[str, Any]
Change = Callable[[Json], None]


def emitter(effect: Json, name: str) -> Json:
    found: Json = next(e for e in effect["emitters"] if e["id"] == name)
    return found


def no_flame(effect: Json) -> None:
    effect["emitters"].remove(emitter(effect, "flame_body"))


def half_as_many(effect: Json) -> None:
    for name in ("flame_body", "flame_core", "smoke"):
        emitter(effect, name)["spawn"]["rate"] /= 2


def many_sparks(effect: Json) -> None:
    """Hundreds are simulated by the GPU. The effect ends, so that this is seen too."""
    effect["loop"] = False
    emitter(effect, "smoke")["life"] = 1.5
    embers = emitter(effect, "embers")
    embers["spawn"]["rate"] = 300
    embers["init"]["size"] = {"random": [3, 6]}


def dim(effect: Json) -> None:
    for name in ("far", "near", "thin", "trail", "glass", "stone"):
        emitter(effect, name)["init"]["color"] = [0.35, 0.35, 0.35]


def no_lamps(effect: Json) -> None:
    for name in ("lamp", "behind"):
        effect["emitters"].remove(emitter(effect, name))


def late(effect: Json) -> None:
    for each in effect["emitters"]:
        each["life"] = 1.8


def endless(effect: Json) -> None:
    emitter(effect, "mark").update(life=60)


LOOKS, STAYS = "frames are not ours", "is still active"
CHANGED, ABSENT = "was made from another state of the effect", "is not in the project"
# The effect, what is wrong with it in Unreal, and what an error of the review must say.
BROKEN: dict[str, tuple[str, Change, str]] = {
    "without its flame": ("brazier", no_flame, LOOKS),
    "with half as many particles": ("brazier", half_as_many, LOOKS),
    "30% darker": ("lit", dim, LOOKS),
    "without its lamps": ("lit", no_lamps, LOOKS),
    "ends 0.3 s late": ("lit", late, LOOKS),
    "never ends": ("lit", endless, STAYS),
}
# What the pictures cannot tell from chance. The read-back of the export compares the rate, so it is found there.
BLIND = ("with half as many particles",)
GOOD = ("brazier", "lit", "variety", "crowd")


def effects() -> dict[str, Path]:
    shutil.copytree(BRAZIER, WORK / "brazier")
    crowd = WORK / "crowd"
    shutil.copytree(BRAZIER, crowd)
    change(crowd, "manifest.json", lambda manifest: manifest.update(id="biomes/crowd", name="Crowd"))
    change(crowd, "effect.json", many_sparks)
    return {
        "brazier": WORK / "brazier",
        "lit": lit.write(WORK / "lit"),
        "variety": variety.write(WORK / "variety"),
        "crowd": crowd,
    }


def plan_of(effect: Path) -> Json:
    file = effect.with_suffix(".plan.json")
    answer = run("check", effect, "--target", "niagara", "--plan", file)
    if answer.returncode != 0:
        raise RuntimeError(answer.stdout + answer.stderr)
    plan: Json = json.loads(file.read_text("utf8"))
    return plan


def review(effect: Path, project: Path, name: str) -> Json:
    out = WORK / f"{name.replace(' ', '-')}.pictures"
    command = ["review", effect, "--target", "niagara", "--project", project, "--engine", host.ENGINE, "--out", out]
    answer = run(*map(str, command), timeout=600)
    if answer.returncode not in (0, 2):
        raise RuntimeError(answer.stderr)
    report: Json = json.loads(answer.stdout)
    errors = [error["message"] for error in report["errors"]]
    print(name, "passed" if report["passed"] else errors, flush=True)
    return {"passed": report["passed"], "errors": errors, **report.get("unreal", {})}


def caught(found: Json, reason: str) -> Json:
    return {"caught": any(reason in error for error in found["errors"]), **found}


def main() -> int:
    parser = argparse.ArgumentParser(description="Breaks exported effects and reviews them")
    parser.add_argument("project", type=Path)
    parser.add_argument("--evidence", type=Path, help="a folder for the results")
    parser.add_argument("cases", nargs="*", help="of the broken ones; all by default")
    chosen = parser.parse_args()
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    good = effects()
    plans = {name: plan_of(effect) for name, effect in good.items()}
    broken: Json = {}
    for case, (name, breaks, reason) in BROKEN.items():
        if chosen.cases and case not in chosen.cases:
            continue
        folder = WORK / f"{case.replace(' ', '-')}"
        shutil.copytree(good[name], folder)
        change(folder, "effect.json", breaks)
        mark = exporter.mark_of(plans[name], good[name])
        with mock.patch.object(exporter, "mark_of", lambda plan, files, mark=mark: mark):
            exporter.export(plan_of(folder), chosen.project, folder, "/Game/VFX")
        broken[case] = {"effect": name, **caught(review(good[name], chosen.project, case), reason)}

    # What the review must say without a look at a picture.
    folder = WORK / "changed"
    shutil.copytree(good["brazier"], folder)
    change(folder, "effect.json", half_as_many)
    fine = {}
    for name in GOOD:
        exporter.export(plans[name], chosen.project, good[name], "/Game/VFX")
        fine[name] = review(good[name], chosen.project, name)
    case = "changed after the export"
    broken[case] = {"effect": "brazier", **caught(review(folder, chosen.project, case), CHANGED)}
    change(folder, "manifest.json", lambda manifest: manifest.update(id="biomes/never-exported", name="Never Exported"))
    case = "never exported"
    broken[case] = {"effect": "brazier", **caught(review(folder, chosen.project, case), ABSENT)}

    content: Json = {"about": (__doc__ or "").split("\n\n")[3].strip().replace("\n", " "), "engine": "Unreal 5.9"}
    content |= {"not_seen_in_pictures": BLIND, "broken": broken, "good": fine}
    text = json.dumps(content, indent=1) + "\n"
    ((chosen.evidence or WORK) / "niagara-review.json").write_text(text, "utf8", newline="\n")
    missed = [case for case, found in broken.items() if not found["caught"] and case not in BLIND]
    missed += [name for name, found in fine.items() if not found["passed"]]
    print("wrong:", missed)
    return 2 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
