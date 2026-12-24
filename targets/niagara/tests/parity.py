"""Do our materials look the same in Unreal? Draws an effect with both renderers and measures the difference.

    python -B -m targets.niagara.tests.parity PROJECT.uproject [--no-export] [--evidence FOLDER]

Not part of the gate: it needs Unreal with a GPU, and some minutes. The effect is tests/fixtures/parity.py, one cell for
each layer. Both pictures are linear light, without bloom and tone mapping, from the same camera. The sheet has our
picture, that of Unreal, and the difference four times as strong; the numbers are by cell.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "targets" / "niagara")]
import host  # noqa: E402
from export import ExportError, export  # noqa: E402

from tests.fixtures import parity as fixture  # noqa: E402
from tests.fixtures.brazier_assets import png  # noqa: E402

WORK = ROOT / "zig-out" / "parity"
STEPS = 45
SIZE, DETAIL = (
    (1024, 512),
    2,
)  # of the picture, and pixels drawn for each of its own on both sides, as our renderer does
PITCH, DISTANCE, ACROSS = -60.0, 2000.0, 640.0
# The most that a cell may differ, and the least that it must show: without that, two empty pictures would agree.
MEAN, MOST, SEEN = 0.015, 0.1, 0.02
Json = dict[str, Any]
Picture = np.ndarray[Any, np.dtype[np.float32]]
AXES = {
    "forward": [math.cos(math.radians(PITCH)), 0.0, math.sin(math.radians(PITCH))],
    "right": [0.0, 1.0, 0.0],
    "up": [-math.sin(math.radians(PITCH)), 0.0, math.cos(math.radians(PITCH))],
}
TAN = [ACROSS / DISTANCE, ACROSS / DISTANCE * SIZE[1] / SIZE[0]]
EYE = [-DISTANCE * a + b for a, b in zip(AXES["forward"], [0, 0, fixture.PLATE], strict=True)]


def ours(effect: Path) -> tuple[Picture, dict[str, float]]:
    """The picture, and the number `random` that each cell has in it."""
    camera, out = WORK / "camera.json", effect.with_suffix(".bin")
    camera.write_text(json.dumps({**AXES, "eye": EYE, "tan": TAN, "size": SIZE}), "utf8")
    command = [ROOT / "zig-out/bin/uzvfx-tests.exe", "picture", effect, STEPS, camera, out]
    subprocess.run([str(part) for part in command], check=True)
    texels = np.fromfile(out, np.float16).reshape(SIZE[1] * DETAIL, SIZE[0] * DETAIL, 4)
    return texels[..., :3].astype(np.float32), json.loads(out.with_suffix(".json").read_text("utf8"))


def same_chance(plan: Json, random: dict[str, float]) -> None:
    """Each engine throws its own dice. For the picture Unreal gets our number for the materials."""
    for emitter in plan["systems"][0]["emitters"]:
        first = next(m for m in emitter["modules"] if m.get("module") == "InitializeParticle")
        # Unreal keeps six digits behind the point.
        given = ["Material Random", {"type": "float", "value": round(random[emitter["name"]], 6)}]
        first["inputs"] = [entry for entry in first["inputs"] if entry[0] != given[0]] + [given]


def theirs(project: Path, plan: Json) -> Picture:
    out = WORK / "unreal.bin"
    fov = 2 * math.degrees(math.atan(TAN[0]))
    job = {
        "system": f"/Game/VFX/{plan['folder']}/{plan['systems'][0]['name']}",
        "steps": STEPS,
        "camera": {"eye": EYE, "pitch": PITCH, "yaw": 0, "fov": fov},
        "pixels": [side * DETAIL for side in SIZE],
        "picture": out.as_posix(),
    }
    outcome = host.run(project, Path(__file__).with_name("parity_capture.py"), "parity", job, gpu=True)
    if not outcome.ok:
        raise RuntimeError(f"{(outcome.answer or {}).get('error')} (log: {outcome.log})")
    texels: Picture = np.fromfile(out, np.float32).reshape(SIZE[1] * DETAIL, SIZE[0] * DETAIL, 3)
    return texels


def smaller(picture: Picture) -> Picture:
    """Each pixel the mean of those drawn for it."""
    rows, columns = SIZE[1], SIZE[0]
    means: Picture = picture.reshape(rows, DETAIL, columns, DETAIL, 3).mean(axis=(1, 3))
    return means


def cell(index: int) -> tuple[slice, slice]:
    """The pixels of a cell: a square around its place on the plate."""
    x, y = fixture.place(index)
    up = x * AXES["up"][0]
    middle = (SIZE[1] / 2 * (1 - up / (TAN[1] * DISTANCE)), SIZE[0] / 2 * (1 + y / (TAN[0] * DISTANCE)))
    half = fixture.ACROSS / 2 * SIZE[0] / 2 / ACROSS
    rows, columns = ((max(0, round(at - half)), round(at + half)) for at in middle)
    return slice(*rows), slice(*columns)


ABOUT = """The materials in Unreal beside ours: by cell of tests/fixtures/parity.py the mean difference, the one that \
all but a hundredth of the pixels keep, and how much the cell changes the plate behind it. Shares of the brightness of \
the cell, in linear light."""


def measure(a: Picture, b: Picture, behind: Picture) -> dict[str, float]:
    """`mean` and `most` (all but one pixel in a hundred) of the difference, as shares of the brightness of the cell,
    and `seen`: how much the cell differs from the plate alone, in the same measure."""
    bright = float(np.percentile(a.max(axis=2), 95))
    away = np.abs(a - b).max(axis=2) / bright
    seen = np.abs(a - behind).max(axis=2) / bright
    return {
        "mean": round(float(away.mean()), 4),
        "most": round(float(np.percentile(away, 99)), 4),
        "seen": round(float(seen.mean()), 4),
    }


def shown(picture: Picture) -> bytes:
    """As a screen wants it. Above 1 it is cut."""
    light = np.clip(picture, 0, 1)
    return bytes(
        np.round(np.where(light <= 0.0031308, light * 12.92, 1.055 * light ** (1 / 2.4) - 0.055) * 255).astype(np.uint8)
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Compares the materials in Unreal with ours")
    parser.add_argument("project", type=Path)
    parser.add_argument("--no-export", action="store_true", help="draw the system of the last run")
    parser.add_argument("--evidence", type=Path, help="a folder for the sheet and the numbers")
    chosen = parser.parse_args()
    shutil.rmtree(WORK, ignore_errors=True)
    effect, plan_file = fixture.write(WORK / "effect"), WORK / "plan.json"
    a, random = ours(effect)
    behind, _ = ours(fixture.write(WORK / "plate", alone=True))
    check = [ROOT / "zig-out/bin/uzvfx.exe", "check", effect, "--target", "niagara", "--plan", plan_file]
    subprocess.run([str(part) for part in check], check=True, stdout=subprocess.DEVNULL)
    plan = json.loads(plan_file.read_text("utf8"))
    same_chance(plan, random)
    if not chosen.no_export:
        try:
            export(plan, chosen.project, effect, "/Game/VFX")
        except ExportError as error:
            print("\n".join(error.problems), file=sys.stderr)
            return 1
    a, b = smaller(a), smaller(theirs(chosen.project, plan))
    behind = smaller(behind)
    folder = chosen.evidence or WORK
    sheet = np.concatenate([a, b, np.abs(a - b) * 4])
    (folder / "parity.png").write_bytes(png(SIZE[0], SIZE[1] * 3, 3, shown(sheet)))
    cells = {name: measure(a[cell(i)], b[cell(i)], behind[cell(i)]) for i, name in enumerate(fixture.cells())}
    limits = {"mean": MEAN, "most": MOST, "seen": SEEN}
    content = {"about": ABOUT, "engine": "Unreal 5.9", "limits": limits, "cells": cells}
    (folder / "parity.json").write_text(json.dumps(content, indent=1) + "\n", "utf8", newline="\n")
    failed = 0
    for name, found in cells.items():
        good = found["mean"] <= MEAN and found["most"] <= MOST and found["seen"] >= SEEN
        failed += not good
        print(
            "ok    " if good else "FAILED", f"{name:15}", "  ".join(f"{key} {value:g}" for key, value in found.items())
        )
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
