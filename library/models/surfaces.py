# ruff: noqa: E501
"""The surfaces that the pieces are made of: photographs from straight above, drawn by the program Codex.

    python -B -m library.models.surfaces [name ...]    library/models/surfaces/<name>.jpg

A picture that is there is not made again: delete it first. `library.models.skin` lays them on the pieces.
"""

from __future__ import annotations

import concurrent.futures as cf
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent / "surfaces"
WORK = HERE.parents[2] / "zig-out" / "surfaces"
SIZE = 1024

ORDER = """Use your image generation tool once to make exactly one picture, and then stop. Do not run any command and do not read any file.

The picture: a material scan, square, 1:1, that shows ONLY a flat surface seen exactly from above, filling the whole frame edge to edge.
SURFACE: {what} The picture is {wide} cm wide.
RULES: a real photograph with cross-polarised, perfectly even light: colour only, no shadows, no highlights, no reflections, no vignette, no perspective. The same density everywhere, no single striking feature, so that it can be repeated as a tile without a visible border. Fine detail down to the millimetre. No objects, no borders, no text."""

# How many centimetres the picture shows, and of what.
SURFACES = {
    "iron": (
        30,
        "old hand-forged iron, dark grey-brown, hammered, with patches of dry orange-brown rust in the hollows, pitted scale, and worn bare metal on what stands out.",
    ),
    "basalt": (
        40,
        "freshly broken dark basalt: blue-grey to brown-grey, fine crystals, scattered pores, chalky impact marks, thin rust-brown stains along hair cracks, a little pale dust.",
    ),
    "paving": (
        50,
        "worn old paving stone of a dungeon: grey-brown sandstone and limestone, dark damp stains, dry pale lichen spots, soot, scratches, small chips that show lighter stone.",
    ),
    "flint": (
        25,
        "broken dark flint: smoky grey to nearly black with paler clouds and thin milky bands, small shell-shaped flakes, spots of chalky cream-coloured old skin.",
    ),
    "crust": (
        40,
        "the burnt crust of an iron-stone meteorite: black to dark brown, flaked, fine shrinkage cracks, rust-brown patches, small places where bright grey metal grains show.",
    ),
    "bark": (
        30,
        "the bark of a very old dead root: long split fibres that all run from top to bottom, grey-brown and dark brown, with paler dry wood in the splits, some grey lichen and dried earth.",
    ),
    "bone": (
        25,
        "very old dry bone out of a grave: ivory to brown-grey, fine pores, thin branching cracks filled with dark earth, brown stains, some places polished pale.",
    ),
    "ice": (
        60,
        "thick frosted glacier ice: grey-white with darker clear places, white veins and healed cracks, trapped bubbles, a little grey silt. No blue tint, nearly without colour.",
    ),
    "hide": (
        30,
        "the skin of a mummy out of a dry grave: thin leathery hide, grey-brown with pale ashen and dark brown patches, fine wrinkles that cross each other, pores, dry flakes, a few healed scars, some earth in the folds.",
    ),
    "earth": (
        60,
        "earth and rubble torn out of the ground: dark brown soil, clumps, broken stone and gravel of every size from grit to four centimetres, some thin roots, dry dust.",
    ),
}


def order(name: str) -> str:
    wide, what = SURFACES[name]
    codex = shutil.which("codex")
    if not codex:
        return f"FAILED {name}: the program codex is not installed"
    argv = [
        codex,
        "exec",
        "--skip-git-repo-check",
        "--ephemeral",
        "--ignore-user-config",
        "-s",
        "read-only",
        "--json",
        "-C",
        WORK,
        "-",
    ]
    done = subprocess.run(
        [str(word) for word in argv],
        input=ORDER.format(what=what, wide=wide),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=600,
    )
    events = [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]
    thread = next((event["thread_id"] for event in events if event.get("type") == "thread.started"), None)
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    made = sorted((home / "generated_images" / thread).glob("*.png")) if thread else []
    if not made:
        return f"FAILED {name}: no picture came back"
    HERE.mkdir(exist_ok=True)
    Image.open(made[-1]).convert("RGB").resize((SIZE, SIZE), Image.Resampling.LANCZOS).save(
        HERE / f"{name}.jpg", quality=92, subsampling=0
    )
    return name


def main(names: list[str]) -> int:
    WORK.mkdir(parents=True, exist_ok=True)
    with cf.ThreadPoolExecutor(4) as pool:
        said = list(pool.map(order, [name for name in names or SURFACES if not (HERE / f"{name}.jpg").exists()]))
    print("\n".join(said))
    return int(any(line.startswith("FAILED") for line in said))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
