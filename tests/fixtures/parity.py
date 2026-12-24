"""An effect to compare a picture of an engine with ours: one cell for each layer, and one for each way to draw.

    python -m tests.fixtures.parity <folder>

The cells float above a plate with a texture, which hides the floor of our review scene and shows what each blend mode
does to the picture behind. Everything stands still but its clock. No material is lit, because the light belongs to the
level and not to the effect.
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

from tests.fixtures import variety
from tests.fixtures.brazier_assets import dome_mesh

PLATE = 400  # centimetres above the floor
ACROSS, ALONG = 160, 185  # between two cells, to the right and up in the picture
COLUMNS = 6
SOFT = 30
# What floats is seen higher in the picture, by a camera that looks down 60 degrees. So it stands nearer to the camera.
NEARER = math.tan(math.radians(30))

Json = dict[str, Any]


def use(name: str, **inputs: Any) -> Json:
    return {"layer": f"layer.{name}", "inputs": inputs}


def cells() -> dict[str, tuple[Json, Json]]:
    """By name the material, and what its emitter has beside the usual."""
    fine, noise = {"texture": "noise", "channel": "noise_fine"}, {"texture": "noise", "channel": "noise"}
    sample, ramp = (
        use("sample_channel", map=fine),
        use("ramp", gradient={"texture": "fire_ramp"}, intensity=1.5, offset=0),
    )
    disc = use("radial_mask", stretch=[1, 1], power=0.6)
    scroll = use("scroll", tile=[1.5, 1], speed=[0.3, -0.2])
    return {
        "sample_channel": ({"blend": "alpha", "layers": [sample, ramp]}, {}),
        "scroll": ({"blend": "alpha", "layers": [scroll, sample, ramp]}, {}),
        "wobble": (
            {
                "blend": "alpha",
                "layers": [use("wobble", noise=noise, tile=[0.6, 0.5], speed=[0, -0.7], strength=0.22), sample, ramp],
            },
            {},
        ),
        "flipbook": (
            {"blend": "alpha", "layers": [use("flipbook", map={"texture": "sheet", "channel": "density"}), ramp]},
            {"start_frame": 2.5},
        ),
        "radial_mask": (
            {"blend": "alpha", "layers": [use("radial_mask", stretch=[1.3, 0.9], power=0.6)]},
            {"color": [0.1, 0.4, 0.9], "opacity": 0.8, "rotation": 25, "size": {"width": 80, "height": 120}},
        ),
        "mask": (
            {
                "blend": "alpha",
                "layers": [sample, use("mask", map={"texture": "noise", "channel": "height"}, bend=0.3), ramp],
            },
            {},
        ),
        "erosion": (
            {
                "blend": "alpha",
                "layers": [sample, disc, use("erosion", threshold={"curve": "erode"}, softness=0.28), ramp],
            },
            {},
        ),
        "ramp": (
            {
                "blend": "additive",
                "layers": [
                    sample,
                    disc,
                    use("ramp", gradient={"texture": "fire_ramp"}, intensity=6, offset={"curve": "shift"}),
                ],
            },
            {"color": [1, 0.7, 0.4]},
        ),
        "opacity": ({"blend": "additive", "layers": [disc, use("opacity", value={"curve": "leave"})]}, {}),
        # It goes through the plate.
        "soft_depth": ({"blend": "alpha", "layers": [use("soft_depth", distance=SOFT)]}, {"height": 10}),
        "coverage": ({"blend": "cover", "layers": [sample, disc, ramp, use("coverage", value=0.5)]}, {}),
        "refraction": ({"blend": "distort", "layers": [sample, disc, use("refraction", strength=12)]}, {}),
        "fresnel": (
            {"blend": "additive", "two_sided": False, "layers": [use("fresnel", power=1.5, least=0.1)]},
            {"render": {"kind": "mesh", "mesh": "dome"}, "color": [0.2, 0.8, 0.5]},
        ),
        "masked": ({"blend": "masked", "layers": [sample, disc, ramp]}, {}),
        "decal": (
            {"blend": "cover", "layers": [sample, disc, ramp, use("coverage", value=0.7)]},
            {
                "render": {"kind": "decal", "depth": 30},
                "height": 0,
                "rotation": 30,
                "size": {"width": 100, "height": 150},
            },
        ),
        "ribbon": (
            {
                "blend": "alpha",
                "layers": [use("sample_channel", map=noise), ramp, use("opacity", value={"curve": "leave"})],
            },
            {"render": {"kind": "ribbon"}, "size": 40},
        ),
    }


def place(index: int) -> tuple[int, float]:
    """The middle of a cell on the plate: X is up in the picture, and Y to the right."""
    return (1 - index // COLUMNS) * ALONG, (index % COLUMNS - (COLUMNS - 1) / 2) * ACROSS


def effect(alone: bool = False) -> Json:
    """`alone`: only the plate."""
    emitters, materials, curves = [], {}, {}
    materials["plate"] = {
        "blend": "solid",
        "layers": [
            use("scroll", tile=[9, 9], speed=[0, 0]),  # fine enough to show what a refraction moves
            use("sample_channel", map={"texture": "noise", "channel": "noise_fine"}),
            use("ramp", gradient={"texture": "fire_ramp"}, intensity=0.4, offset=0),
        ],
    }
    common = {"phase": "main", "importance": "cosmetic", "space": "world", "life": 2}
    emitters.append(
        {
            "id": "plate",
            **common,
            "spawn": {"count": 1},
            "init": {"position": [0, 0, PLATE], "size": 1600, "color": [0.4, 0.7, 1]},
            "render": [{"kind": "sprite", "material": "plate", "facing": "ground"}],
        }
    )
    for index, (name, (material, own)) in enumerate(cells().items() if not alone else ()):
        x, y = place(index)
        own = dict(own)
        renderer = {"kind": "sprite", **own.pop("render", {}), "material": name}
        height = own.pop("height", 60)
        z = PLATE + height
        x = round(x - height * NEARER, 3)
        init = {"position": [x, y, z], "size": 120, **own}
        spawn: Json = {"count": 1}
        if renderer["kind"] == "ribbon":
            curves["path"] = {
                "interpolation": "linear",
                "keys": [
                    [i / 16, x - 30 + round(70 * math.sin(math.pi * i / 16), 3), y - 60 + i * 7.5, z] for i in range(17)
                ],
            }
            init["position"] = {"curve": "path"}
            spawn = {"rate": 40, "duration": 0.7}
        emitters.append({"id": name, **common, "spawn": spawn, "init": init, "render": [renderer]})
        materials[name] = material
    return {
        "duration": 1,
        "loop": False,
        "seed": 3,
        "bounds": {"min": [-900, -900, 300], "max": [900, 900, 600]},
        "curves": {
            "erode": {"interpolation": "smooth", "keys": [[0, 0.1], [1, 0.9]]},
            "shift": {"interpolation": "linear", "keys": [[0, -0.2], [1, 0.2]]},
            "leave": {"interpolation": "smooth", "keys": [[0, 1], [1, 0]]},
            **curves,
        },
        "phases": [{"id": "main", "kind": "cast", "start": 0, "duration": 1}],
        "emitters": emitters,
        "materials": materials,
    }


def write(folder: Path, alone: bool = False) -> Path:
    variety.write(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    mesh = dome_mesh("dome", 0.5, 0.4, 32, 8)
    (folder / "models/dome.glb").write_bytes(mesh)
    dome = {"id": "dome", "kind": "mesh", "file": "models/dome.glb", "origin": variety.OWN}
    manifest["assets"].append({**dome, "sha256": hashlib.sha256(mesh).hexdigest()})
    manifest.update(id="attacks/parity", name="Parity")
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (folder / "effect.json").write_text(json.dumps(effect(alone)), encoding="utf-8")
    return folder


if __name__ == "__main__":
    write(Path(sys.argv[1]))
