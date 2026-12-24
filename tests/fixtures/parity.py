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
from tests.fixtures.brazier_assets import dome_mesh, noise, png

PLATE = 400  # centimetres above the floor
ACROSS, ALONG = 160, 185  # between two cells, to the right and up in the picture
COLUMNS, ROWS = 8, 3
SOFT = 30
# What floats is seen higher in the picture, by a camera that looks down 60 degrees. So it stands nearer to the camera.
NEARER = math.tan(math.radians(30))

Json = dict[str, Any]


def use(name: str, **inputs: Any) -> Json:
    return {"layer": f"layer.{name}", "inputs": inputs}


def books(cell: int = 32, grid: int = 4) -> dict[str, tuple[bytes, dict[str, str]]]:
    """The two sheets of a simulation (`uzvfx generate`): a cloud that grows, turns to the right and cools."""
    size = cell * grid
    body, light = bytearray(), bytearray()
    for y in range(size):
        for x in range(size):
            time = (y // cell * grid + x // cell) / (grid * grid - 1)
            u, v = (x % cell + 0.5) / cell * 2 - 1, (y % cell + 0.5) / cell * 2 - 1
            lump = noise((u + 1) / 2, (v + 1) / 2, 4, 7)
            inside = max(0.0, min(1.0, (0.5 + 0.35 * time - math.hypot(u, v)) * 4 + lump - 0.5))
            body += bytes(
                round(p) for p in (255 * inside * lump * (1 - time * 0.6), 255 * inside, 128 + 30 * v, 128 - 22 * u)
            )
            light += bytes(round(p) for p in (128 + 90 * u * inside, 128 + 90 * v * inside, 255 * (0.4 + 0.6 * lump)))
    return {
        "book": (
            png(size, size, 4, bytes(body)),
            {"r": "temperature", "g": "density", "b": "motion_x", "a": "motion_y"},
        ),
        "book_light": (png(size, size, 3, bytes(light)), {"r": "normal_x", "g": "normal_y", "b": "light"}),
    }


def relief(size: int = 64) -> bytes:
    """Of a mesh, as library/models makes it: waves that run to the right and down, open and high on their backs."""
    pixels = bytearray()
    for y in range(size):
        for x in range(size):
            a, b = 2 * math.pi * 4 * (x + 0.5) / size, 2 * math.pi * 3 * (y + 0.5) / size
            high = (2 + math.sin(a) + math.sin(b)) / 4
            faces = (128 - 60 * math.cos(a), 128 - 60 * math.cos(b))
            pixels += bytes(round(p) for p in (*faces, 255 * (0.3 + 0.7 * high), 255 * high))
    return png(size, size, 4, bytes(pixels))


def grain(size: int = 64) -> bytes:
    """The colour of a surface, around a third of white, and how it shines: warm spots on a cold ground."""
    pixels = bytearray()
    for y in range(size):
        for x in range(size):
            high = (1 + math.sin(2 * math.pi * 5 * x / size) * math.sin(2 * math.pi * 4 * y / size)) / 2
            pixels += bytes(round(p) for p in (110 + 100 * high, 130 + 40 * high, 170 - 60 * high, 60 + 160 * high))
    return png(size, size, 4, bytes(pixels))


BOOK = {"book": {"texture": "book"}, "mirror": 1, "pace": 0.7}
SMOKE = {"light": {"texture": "book_light"}, "thickness": 0.8, "relief": 1.2, "shade": 0.9}


def cells() -> dict[str, tuple[Json, Json]]:
    """By name the material, and what its emitter has beside the usual."""
    fine, coarse = {"texture": "noise", "channel": "noise_fine"}, {"texture": "noise", "channel": "noise"}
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
                "layers": [use("wobble", noise=coarse, tile=[0.6, 0.5], speed=[0, -0.7], strength=0.22), sample, ramp],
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
        "sweep": ({"blend": "alpha", "layers": [use("sweep", head=0.8, tail=0.7, thin=1.6)]}, {"rotation": 15}),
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
            {
                "blend": "additive",
                "two_sided": False,
                "layers": [
                    use("fresnel", power=1.5, least=0.1),
                    use("rim", color=[0.4, 0.1, 0.9], power=2, inside=0.2),
                ],
            },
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
                "layers": [use("sample_channel", map=coarse), ramp, use("opacity", value={"curve": "leave"})],
            },
            {"render": {"kind": "ribbon"}, "size": 40},
        ),
        "smoke_book": (
            {
                "blend": "cover",
                "layers": [
                    use("smoke_book", **BOOK, **SMOKE),
                    use("burn", gradient={"texture": "fire_ramp"}, intensity=2, cooled={"curve": "cool"}),
                ],
            },
            {"color": [0.3, 0.4, 0.6], "opacity": 0.9, "rotation": 25},
        ),
        "fire_book": ({"blend": "additive", "layers": [use("fire_book", **BOOK), ramp]}, {"start_frame": 2.5}),
        "polar": (
            {"blend": "alpha", "layers": [use("polar", tile=[2, 0.7], speed=[0, -0.3], twist=0.2), sample, disc, ramp]},
            {},
        ),
        "strike": (
            {
                "blend": "additive",
                "layers": [
                    use("strike", book={"texture": "sheet"}, rate=0),
                    use("filament", core=[0.7, 0.8, 1], halo=[0.1, 0.2, 0.6]),
                ],
            },
            {},
        ),
        "brand": (
            {
                "blend": "alpha",
                "layers": [
                    use("strike", book={"texture": "sheet"}, rate=0),
                    use("brand", line_part=0.8, around=0.5),
                    use("filament", core=[0.4, 0.2, 0.1], halo=[0.1, 0.1, 0.1]),
                ],
            },
            {},
        ),
        "pull": ({"blend": "distort", "layers": [disc, use("pull", strength=25, hole=0.2)]}, {}),
        "tail": ({"blend": "additive", "layers": [sample, use("tail", cooled=0.7), ramp]}, {"rotation": 90}),
        "tear": (
            {"blend": "alpha", "layers": [sample, use("tear", **{"from": 0.1, "to": 0.8}, soft=0.1), ramp]},
            {"rotation": 15},
        ),
    }


def place(index: int) -> tuple[float, float]:
    """The middle of a cell on the plate: X is up in the picture, and Y to the right."""
    return ((ROWS - 1) / 2 - index // COLUMNS) * ALONG, (index % COLUMNS - (COLUMNS - 1) / 2) * ACROSS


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
            "cool": {"interpolation": "linear", "keys": [[0, 0], [1, 0.3]]},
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
    for name, (picture, channels) in books().items():
        (folder / f"textures/{name}.png").write_bytes(picture)
        sheet = {"kind": "flipbook", "file": f"textures/{name}.png", "color_space": "linear", "channels": channels}
        frames = {"columns": 4, "rows": 4, "frames": 16, "fps": 12, "loop": False}
        entry = {"id": name, **sheet, **frames, "origin": variety.OWN}
        manifest["assets"].append({**entry, "sha256": hashlib.sha256(picture).hexdigest()})
    waves = relief()
    (folder / "textures/waves.png").write_bytes(waves)
    channels = {"r": "normal_x", "g": "normal_y", "b": "light", "a": "height"}
    entry = {"id": "waves", "kind": "texture", "file": "textures/waves.png", "color_space": "linear", "tiling": False}
    entry |= {"channels": channels, "origin": variety.OWN, "sha256": hashlib.sha256(waves).hexdigest()}
    manifest["assets"].append(entry)
    skin = grain()
    (folder / "textures/grain.png").write_bytes(skin)
    channels = {"r": "red", "g": "green", "b": "blue", "a": "alpha"}
    entry = {"id": "grain", "kind": "texture", "file": "textures/grain.png", "color_space": "srgb", "tiling": True}
    entry |= {"channels": channels, "origin": variety.OWN, "sha256": hashlib.sha256(skin).hexdigest()}
    manifest["assets"].append(entry)
    moving = {"tile": "float2", "speed": "float2"}
    numbers = {name: "float" for name in ("mirror", "pace", "thickness", "relief", "shade")}
    for entry in (
        variety.layer("smoke_book", "SmokeBook", "source", {"book": "book", "light": "texture", **numbers}),
        variety.layer("fire_book", "FireBook", "source", {"book": "book", "mirror": "float", "pace": "float"}),
        variety.layer("burn", "Burn", "color", {"gradient": "texture", "intensity": "float", "cooled": "float"}),
        variety.layer("sweep", "Sweep", "shape", {"head": "float", "tail": "float", "thin": "float"}),
        variety.layer("rim", "Rim", "color", {"color": "float3", "power": "float", "inside": "float"}),
        variety.layer("gloss", "Gloss", "source", {"least": "float", "most": "float"}),
        variety.layer("carved", "Carved", "source", {"maps": "texture", "strength": "float", "hollow": "float"}),
        variety.layer(
            "skin", "Skin", "source", {"map": "texture", "strength": "float", "shine": "float", "bump": "float"}
        ),
        variety.layer(
            "seams", "Seams", "color", {"color": "float3", "level": "float", "soft": "float", "flicker": "float"}
        ),
        variety.layer("polar", "Polar", "coordinates", {"tile": "float2", "speed": "float2", "twist": "float"}),
        variety.layer("strike", "Strike", "source", {"book": "book", "rate": "float"}),
        variety.layer("filament", "Filament", "color", {"core": "float3", "halo": "float3"}),
        variety.layer("brand", "Brand", "shape", {"line_part": "float", "around": "float"}),
        variety.layer("pull", "Pull", "output", {"strength": "float", "hole": "float"}),
        variety.layer("tail", "Tail", "shape", {"cooled": "float"}),
        variety.layer("tear", "Tear", "shape", {"from": "float", "to": "float", "soft": "float"}),
        variety.layer("waves", "Waves", "source", {"map": "channel", **moving, "strength": "float"}),
        variety.layer("lens", "Lens", "source", {"strength": "float"}),
        variety.layer("clear", "Clear", "output", {"least": "float", "foam": "float", "soft": "float"}),
        variety.layer("water", "Water", "output", {"deep": "float3", "clear": "float", "foam": "float"}),
    ):
        file = str(entry["file"])
        code = (variety.LAYERS / Path(file).name).read_bytes().replace(b"\r\n", b"\n")
        (folder / file).write_bytes(code)
        manifest["assets"].append({**entry, "sha256": hashlib.sha256(code).hexdigest()})
    manifest.update(id="attacks/parity", name="Parity")
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (folder / "effect.json").write_text(json.dumps(effect(alone)), encoding="utf-8")
    return folder


if __name__ == "__main__":
    write(Path(sys.argv[1]))
