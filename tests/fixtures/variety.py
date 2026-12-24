"""An effect with every renderer and what the brazier does not use: a sweep of 1.2 s that ends in an event.

    python -m tests.fixtures.variety <folder>

It is made from the files of the brazier. `write` gives the folder form.
"""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import sys
from pathlib import Path
from typing import Any

from tests.fixtures.brazier_assets import png

BRAZIER = Path(__file__).resolve().parent / "brazier"
LAYERS = Path(__file__).resolve().parents[2] / "shaders" / "layers"
OWN = {"license": "own", "source": "tests/fixtures/variety.py", "tool": "python"}


def numbered_sheet(grid: int, cell: int) -> bytes:
    """Frame n of n is a disc with a brightness of its own."""
    size, frames = grid * cell, grid * grid
    pixels = bytearray(size * size)
    for y in range(size):
        for x in range(size):
            frame = y // cell * grid + x // cell
            away = math.hypot(x % cell - cell / 2 + 0.5, y % cell - cell / 2 + 0.5)
            pixels[y * size + x] = 55 + 200 * frame // (frames - 1) if away < cell * 0.45 else 0
    return png(size, size, 1, bytes(pixels))


def arc(steps: int, radius: float, height: float) -> list[list[float]]:
    keys = []
    for i in range(steps + 1):
        turn = math.radians(-120 + 240 * i / steps)
        keys.append([i / steps, round(radius * math.cos(turn), 2), round(radius * math.sin(turn), 2), height])
    return keys


def layer(name: str, function: str, stage: str, inputs: dict[str, str]) -> dict[str, Any]:
    return {
        "id": f"layer.{name}",
        "kind": "layer",
        "file": f"shaders/{name}.hlsl",
        "function": function,
        "stage": stage,
        "layer_version": 1,
        "inputs": [{"name": key, "type": kind} for key, kind in inputs.items()],
        "origin": {"license": "own", "source": f"shaders/layers/{name}.hlsl", "tool": "uzvfx"},
    }


def effect() -> dict[str, Any]:
    def use(name: str, **inputs: Any) -> dict[str, Any]:
        return {"layer": f"layer.{name}", "inputs": inputs}

    noise = {"texture": "noise", "channel": "noise"}
    ramp = use("ramp", gradient={"texture": "fire_ramp"}, intensity=3, offset=0.1)
    fade = use("opacity", value={"curve": "leave"})
    round_mask = use("radial_mask", stretch=[1, 1], power=0.6)
    return {
        "duration": 1.2,
        "loop": False,
        "seed": 7,
        "bounds": {"min": [-200, -200, -190], "max": [200, 200, 260]},
        "curves": {
            "sweep": {"interpolation": "linear", "keys": arc(12, 130, 90)},
            "leave": {"interpolation": "smooth", "keys": [[0, 1], [0.5, 1], [1, 0]]},
            "thin": {"interpolation": "smooth", "keys": [[0, 1], [1, 0.1]]},
        },
        "phases": [
            {"id": "swing", "kind": "cast", "start": 0.1, "duration": 0.6},
            {"id": "hit", "kind": "impact", "start": {"event": "hit"}, "duration": 0.5},
        ],
        "emitters": [
            {
                "id": "mark",
                "phase": "swing",
                "importance": "gameplay",
                "space": "world",
                "spawn": {"count": 1},
                "life": 1.6,
                "init": {"size": {"width": 160, "height": 260}, "rotation": 30, "color": [0.02, 0.02, 0.02]},
                "render": [{"kind": "decal", "material": "scorch", "depth": 20}],
            },
            {
                "id": "ring",
                "phase": "hit",
                "importance": "important",
                "space": "world",
                "spawn": {"count": 1},
                "life": 0.5,
                "init": {"size": 180, "position": [0, 0, 4], "color": [2, 0.8, 0.3]},
                "render": [{"kind": "sprite", "material": "edge", "facing": "ground"}],
            },
            {
                "id": "trail",
                "phase": "swing",
                "importance": "gameplay",
                "space": "world",
                "spawn": {"rate": 40},
                "life": 0.35,
                "init": {"position": {"curve": "sweep"}, "size": 46},
                "simulate": [{"module": "scale_size", "value": {"curve": "thin"}}],
                "render": [{"kind": "ribbon", "material": "blade", "tile_length": 90}],
            },
            {
                "id": "pieces",
                "phase": "hit",
                "importance": "cosmetic",
                "space": "world",
                "spawn": {"count": {"random": [6, 9]}},
                "life": {"random": [0.8, 1.1]},
                "init": {
                    "shape": {"kind": "sphere", "radius": 20},
                    "position": [0, 0, 30],
                    "velocity": [
                        {"kind": "cone", "direction": [0, 0, 1], "speed": {"random": [150, 260]}},
                        {"kind": "outward", "speed": 160},
                    ],
                    "scale": {"random": [0.3, 0.6]},
                    "orientation": {"random": [[-90, -90, -180], [90, 90, 180]]},
                    "color": [0.3, 0.25, 0.2],
                },
                "simulate": [
                    {"module": "acceleration", "value": [0, 0, -500]},
                    {"module": "spin", "value": {"random": [-300, 300]}},
                    {"module": "limit_speed", "value": 400},
                ],
                "render": [{"kind": "mesh", "mesh": "coal_bed", "material": "rock"}],
            },
            {
                "id": "shell",
                "phase": "hit",
                "importance": "cosmetic",
                "space": "world",
                "spawn": {"count": 1},
                "life": 0.5,
                "init": {"position": [90, 0, 120], "orientation": [60, 0, 20], "scale": 1.5},
                "render": [{"kind": "mesh", "mesh": "coal_bed", "material": "shell"}],
            },
            {
                "id": "puff",
                "phase": "hit",
                "importance": "cosmetic",
                "space": "world",
                "spawn": {"count": 5},
                "life": 0.6,
                "init": {
                    "shape": {"kind": "line", "from": [-120, 60, 60], "to": [120, 60, 60]},
                    "size": 50,
                    "start_frame": {"random": [0, 3]},
                },
                "simulate": [
                    {"module": "vortex", "center": [0, 0, 0], "axis": [0, 0, 1], "strength": 300},
                    {"module": "attract", "target": [0, 0, 160], "strength": 200},
                    {"module": "scale_opacity", "value": {"curve": "leave"}},
                ],
                "render": [{"kind": "sprite", "material": "puff"}],
            },
            {
                "id": "haze",
                "phase": "hit",
                "importance": "cosmetic",
                "space": "world",
                "spawn": {"count": 1},
                "life": 0.6,
                "init": {
                    "position": [60, -120, 0],
                    "size": {"width": 120, "height": 90},
                    "rotation": 30,
                    "color": [0.7, 0.8, 0.9],
                },
                "render": [{"kind": "volume", "material": "haze", "height": 60}],
            },
        ],
        "materials": {
            "scorch": {"blend": "alpha", "lighting": "lit", "layers": [round_mask, fade]},
            "edge": {
                "blend": "cover",
                "layers": [round_mask, use("erosion", threshold=0.35, softness=0.3), fade, use("coverage", value=0.5)],
            },
            "blade": {
                "blend": "cover",
                "layers": [
                    use("scroll", tile=[1, 1], speed=[0, 0]),
                    use("sample_channel", map=noise),
                    ramp,
                    fade,
                    use("coverage", value=0.6),
                ],
            },
            "haze": {
                "blend": "cover",
                "lighting": "lit",
                "layers": [use("mist", map=noise, density=2, tile=[1, 1], speed=[0.1, 0]), fade],
            },
            "rock": {"blend": "masked", "lighting": "lit", "layers": [round_mask]},
            "shell": {"blend": "additive", "layers": [use("fresnel", power=1.5, least=0.1), fade]},
            "puff": {
                "blend": "alpha",
                "layers": [
                    use("flipbook", map={"texture": "sheet", "channel": "density"}),
                    use("ramp", **ramp["inputs"]),
                ],
            },
        },
    }


def write(folder: Path) -> Path:
    """The folder form, with the hashes that its files have."""
    shutil.copytree(BRAZIER, folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    (folder / "textures/sheet.png").write_bytes(numbered_sheet(4, 32))
    added = [
        {
            "id": "sheet",
            "kind": "flipbook",
            "file": "textures/sheet.png",
            "color_space": "linear",
            "channels": {"r": "density"},
            "columns": 4,
            "rows": 4,
            "frames": 16,
            "fps": 24,
            "loop": False,
            "origin": OWN,
        },
        layer("fresnel", "Fresnel", "shape", {"power": "float", "least": "float"}),
        layer("flipbook", "Flipbook", "source", {"map": "flipbook"}),
        layer("mask", "Mask", "shape", {"map": "channel", "bend": "float"}),
        layer("mist", "Mist", "shape", {"map": "channel", "density": "float", "tile": "float2", "speed": "float2"}),
    ]
    for asset in added:
        name = Path(str(asset["file"])).name
        if asset["kind"] == "layer":
            (folder / "shaders" / name).write_bytes((LAYERS / name).read_bytes().replace(b"\r\n", b"\n"))
        asset["sha256"] = hashlib.sha256((folder / str(asset["file"])).read_bytes()).hexdigest()
    manifest.update(id="attacks/variety", name="Variety", category="Attacks", assets=manifest["assets"] + added)
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (folder / "effect.json").write_text(json.dumps(effect()), encoding="utf-8")
    return folder


if __name__ == "__main__":
    write(Path(sys.argv[1]))
