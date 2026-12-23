"""An effect whose materials are all lit, with a lamp among them: smoke thick, thin and as a ribbon, glass, a stone, a
flake from both sides, a mark on the floor. Nothing is random, so that the light of Unreal can be compared with ours to
the last percent.

    python -m tests.fixtures.lit <folder>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from tests.fixtures import parity
from tests.fixtures.parity import use

Json = dict[str, Any]
FAR, NEAR = [-130.0, 0.0, 100.0], [95.0, 0.0, 105.0]
LAMP, BEHIND = [95.0, 0.0, 45.0], [-15.0, -40.0, 60.0]


def effect() -> Json:
    def one(name: str, position: list[float], render: Json, **init: Any) -> Json:
        return {
            "id": name,
            "phase": "main",
            "importance": "cosmetic",
            "space": "world",
            "spawn": {"count": 1},
            "life": 1.5,
            "init": {"position": position, "color": [0.5, 0.5, 0.5], **init},
            "render": [{"material": name, **render}],
        }

    def lamp(name: str, position: list[float]) -> Json:
        light = {"kind": "light", "color": [1, 0.5, 0.25], "intensity": 0.4, "radius": 150}
        made = one(name, position, {})
        return {**made, "init": {"position": position}, "render": [light]}

    disc = use("radial_mask", stretch=[1, 1], power=0.3)
    line = {"keys": [[i / 16, 20 + i * 9, 70, 40 + i * 3] for i in range(17)], "interpolation": "linear"}
    dome = {"kind": "mesh", "mesh": "dome"}
    flake = {"kind": "mesh", "mesh": "coal_bed"}
    sprite = {"kind": "sprite"}
    trail = one("trail", [0, 0, 0], {"kind": "ribbon"}, size=30)
    trail["spawn"] = {"rate": 40, "duration": 0.7}
    trail["init"]["position"] = {"curve": "line"}
    return {
        "duration": 1,
        "loop": False,
        "seed": 5,
        "bounds": {"min": [-220, -170, -20], "max": [230, 170, 220]},
        "curves": {"line": line},
        "phases": [{"id": "main", "kind": "cast", "start": 0, "duration": 1}],
        "emitters": [
            one("mark", [95, 0, 0], {"kind": "decal", "depth": 10}, size=120, rotation=20, color=[0.6, 0.2, 0.1]),
            one("far", FAR, sprite, size=70),
            one("near", NEAR, sprite, size=70, rotation=40),
            one("thin", [-15, 0, 100], sprite, size=70, opacity=0.35),
            trail,
            one("glass", [-80, 80, 30], dome, scale=0.6, opacity=0.6),
            one("stone", [150, 60, 30], dome, scale=0.6),
            one("front", [-150, -90, 30], flake, scale=0.8, orientation=[20, 0, 0]),
            one("back", [-60, -90, 30], flake, scale=0.8, orientation=[200, 0, 0]),
            lamp("lamp", LAMP),
            lamp("behind", BEHIND),
        ],
        "materials": {
            **{name: {"blend": "alpha", "lighting": "lit", "layers": [disc]} for name in ("far", "near", "mark")},
            "thin": {"blend": "cover", "lighting": "lit", "layers": [disc, use("coverage", value=0.7)]},
            "trail": {"blend": "alpha", "lighting": "lit", "layers": [use("opacity", value=0.8)]},
            "glass": {"blend": "alpha", "lighting": "lit", "layers": [use("opacity", value=1)]},
            **{name: {"blend": "masked", "lighting": "lit", "layers": [disc]} for name in ("front", "back")},
            "stone": {"blend": "solid", "lighting": "lit", "layers": [use("opacity", value=1)]},
        },
    }


def write(folder: Path) -> Path:
    parity.write(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    manifest.update(id="attacks/lit", name="Lit")
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (folder / "effect.json").write_text(json.dumps(effect()), encoding="utf-8")
    return folder


if __name__ == "__main__":
    write(Path(sys.argv[1]))
