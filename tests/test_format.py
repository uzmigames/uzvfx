"""Every rule of the format has a case that breaks it: the brazier with one thing wrong.

The part that a plain JSON Schema can say is checked against the `jsonschema` library too, so that our own
reader of schemas (src/package/schema.cpp) cannot drift from the standard.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from tests.program import BRAZIER, ROOT, report

Json = Any


@dataclass
class Draft:
    """The brazier in memory, to be changed by a case."""

    manifest: Json = field(default_factory=lambda: json.loads((BRAZIER / "manifest.json").read_bytes()))
    effect: Json = field(default_factory=lambda: json.loads((BRAZIER / "effect.json").read_bytes()))
    files: dict[str, bytes | None] = field(default_factory=dict)

    def emitter(self, name: str) -> Json:
        return next(e for e in self.effect["emitters"] if e["id"] == name)

    def asset(self, name: str) -> Json:
        return next(a for a in self.manifest["assets"] if a["id"] == name)

    def layers(self, material: str) -> Json:
        return self.effect["materials"][material]["layers"]

    def replace(self, asset: str, data: bytes) -> None:
        """Other bytes for an asset, with the hash that fits them."""
        self.files[self.asset(asset)["file"]] = data
        self.asset(asset)["sha256"] = hashlib.sha256(data).hexdigest()

    def write(self, folder: Path) -> Path:
        shutil.copytree(BRAZIER, folder)
        self.files.setdefault("manifest.json", json.dumps(self.manifest).encode())
        self.files.setdefault("effect.json", json.dumps(self.effect).encode())
        for name, data in self.files.items():
            path = folder / name
            path.parent.mkdir(exist_ok=True)
            if data is None:
                path.unlink()
            else:
                path.write_bytes(data)
        return folder


@dataclass
class Case:
    change: Callable[[Draft], object]
    file: str
    path: str
    message: str


def put(target: Json, key: str | int, value: Json) -> None:
    target[key] = value


def flipbook(draft: Draft, **changes: Json) -> None:
    asset = draft.asset("noise")
    del asset["tiling"]
    asset |= {"kind": "flipbook", "columns": 4, "rows": 4, "frames": 16, "fps": 24, "loop": True} | changes


def solid_volume(draft: Draft) -> None:
    draft.emitter("smoke")["render"].append({"kind": "volume", "material": "coals", "height": 9})
    draft.effect["materials"]["coals"]["blend"] = "solid"


def masked_decal(draft: Draft) -> None:
    draft.emitter("smoke")["render"].append({"kind": "decal", "material": "coals", "depth": 9})
    draft.effect["materials"]["coals"]["blend"] = "masked"


def texture_for_a_book(draft: Draft) -> None:
    draft.asset(draft.layers("smoke")[1]["layer"])["inputs"][0]["type"] = "book"
    draft.layers("coals")[1]["inputs"]["map"] = {"texture": "noise"}


def negative_curve(draft: Draft) -> None:
    draft.emitter("smoke")["life"] = {"curve": "grow"}
    draft.effect["curves"]["grow"]["keys"][1][1] = -1


def negative_parameter(draft: Draft) -> None:
    draft.emitter("smoke")["life"] = {"parameter": "intensity"}
    draft.effect["parameters"]["intensity"]["min"] = -1


def previewed(draft: Draft, *keys: list[float]) -> None:
    draft.effect["curves"]["rises"] = {"interpolation": "linear", "keys": list(keys)}
    draft.effect["parameters"]["intensity"]["preview"] = "rises"


def cover(draft: Draft, **init: Json) -> Json:
    """The mesh of the coals becomes the character, and what is drawn on it lies over that one."""
    draft.asset("coal_bed")["carrier"] = True
    draft.effect["materials"]["coals"]["blend"] = "additive"
    draft.emitter("coals")["init"] = init
    draft.emitter("coals")["simulate"] = []
    return draft.emitter("coals")


def solid_cover(draft: Draft) -> None:
    cover(draft)
    draft.effect["materials"]["coals"]["blend"] = "solid"


def moved_cover(draft: Draft) -> None:
    cover(draft)["simulate"] = [{"module": "drag", "value": 1}]


def cover_with_a_sprite(draft: Draft) -> None:
    cover(draft)["render"].append({"kind": "sprite", "material": "smoke"})


def born_of_a_stand_in(draft: Draft) -> None:
    draft.emitter("embers")["stand_in"] = True
    put(draft.emitter("smoke"), "spawn", {"from": "embers", "at": "death", "count": 2})


SHADER = b"void Opacity(inout Layer l, float value) { l.fade *= value; }\n"
M, E = "manifest.json", "effect.json"

# What the schemas say.
SCHEMA: dict[str, Case] = {
    "unknown field": Case(lambda d: put(d.effect, "warmup", 2), E, "/warmup", "not a field of the format"),
    "unknown field deep": Case(
        lambda d: put(d.emitter("embers")["init"], "sized", 3), E, "/emitters/4/init/sized", "not a field"
    ),
    "missing field": Case(lambda d: d.effect.pop("bounds"), E, "", "'bounds' is missing"),
    "missing importance": Case(
        lambda d: d.emitter("coals").pop("importance"), E, "/emitters/0", "'importance' is missing"
    ),
    "wrong type": Case(lambda d: put(d.effect, "loop", "yes"), E, "/loop", "must be true or false, not text"),
    "not whole": Case(lambda d: put(d.effect, "seed", 1.5), E, "/seed", "must be a whole number"),
    "too small": Case(lambda d: put(d.effect, "duration", 0), E, "/duration", "must be at least 0.02"),
    "too large": Case(lambda d: put(d.effect, "duration", 601), E, "/duration", "must be at most 600"),
    "below the least": Case(lambda d: put(d.effect, "seed", -1), E, "/seed", "must be at least 0"),
    "wrong unit": Case(
        lambda d: put(d.manifest["conventions"], "length", "m"), M, "/conventions/length", 'must be "cm"'
    ),
    "newer version": Case(lambda d: put(d.manifest, "version", 2), M, "/version", "must be 1"),
    "unknown blend mode": Case(
        lambda d: put(d.effect["materials"]["flame"], "blend", "screen"), E, "/materials/flame/blend", "one of: solid"
    ),
    "blend mode not written": Case(
        lambda d: d.effect["materials"]["flame"].pop("blend"), E, "/materials/flame", "'blend' is missing"
    ),
    "name with a wrong form": Case(
        lambda d: put(d.effect["curves"], "Bad-Name", d.effect["curves"]["grow"]),
        E,
        "/curves/Bad-Name",
        "does not have the form",
    ),
    "escaped path": Case(
        lambda d: put(d.effect["curves"], "a/b~c", d.effect["curves"]["grow"]), E, "/curves/a~1b~0c", "form"
    ),
    "no value form": Case(
        lambda d: put(d.emitter("smoke"), "life", {"randm": [1, 2]}),
        E,
        "/emitters/1/life",
        "number, random, curve, parameter",
    ),
    "two value forms": Case(
        lambda d: put(d.emitter("smoke"), "life", {"random": [1, 2], "curve": "grow"}),
        E,
        "/emitters/1/life",
        "must be one of",
    ),
    "short range": Case(
        lambda d: put(d.emitter("smoke"), "life", {"random": [2]}),
        E,
        "/emitters/1/life/random",
        "must have 2 items, not 1",
    ),
    "life of zero": Case(lambda d: put(d.emitter("smoke"), "life", 0), E, "/emitters/1/life", "must be greater than 0"),
    "vector of two": Case(
        lambda d: put(d.emitter("smoke")["init"], "position", [0, 1]), E, "/emitters/1/init/position", "3 items, not 2"
    ),
    "dark light": Case(
        lambda d: put(d.emitter("smoke")["init"], "color", [1, -1, 0]), E, "/emitters/1/init/color/1", "at least 0"
    ),
    "two ways to count": Case(
        lambda d: put(d.emitter("coals"), "spawn", {"count": 1, "rate": 2}),
        E,
        "/emitters/0/spawn",
        "one of: count, rate",
    ),
    "count of zero": Case(
        lambda d: put(d.emitter("coals"), "spawn", {"count": 0}), E, "/emitters/0/spawn/count", "at least 1"
    ),
    "born along a way without a rate": Case(
        lambda d: put(d.emitter("smoke"), "spawn", {"from": "embers", "at": "path", "count": 2}),
        E,
        "/emitters/1/spawn",
        "'rate'",
    ),
    "unknown module": Case(
        lambda d: put(d.emitter("smoke")["simulate"][1], "module", "gravity"),
        E,
        "/emitters/1/simulate/1",
        "one of: acceleration, drag",
    ),
    "module without its value": Case(
        lambda d: d.emitter("smoke")["simulate"][1].pop("value"), E, "/emitters/1/simulate/1", "'value' is missing"
    ),
    "unknown renderer": Case(
        lambda d: put(d.emitter("glow")["render"][0], "kind", "beam"), E, "/emitters/6/render/0", "one of: sprite, mesh"
    ),
    "emitter that draws nothing": Case(
        lambda d: put(d.emitter("glow"), "render", []), E, "/emitters/6/render", "at least 1 items"
    ),
    "tag twice": Case(lambda d: d.manifest["tags"].append("fire"), M, "/tags/3", "is repeated"),
    "no origin": Case(lambda d: d.asset("noise").pop("origin"), M, "/assets/0", "'origin' is missing"),
    "no licence": Case(
        lambda d: d.asset("noise")["origin"].pop("license"), M, "/assets/0/origin", "'license' is missing"
    ),
    "unknown channel content": Case(
        lambda d: put(d.asset("noise")["channels"], "r", "stuff"), M, "/assets/0/channels/r", "must be one of"
    ),
    "no channels": Case(lambda d: put(d.asset("noise"), "channels", {}), M, "/assets/0/channels", "at least 1 fields"),
    "asset in the wrong folder": Case(
        lambda d: put(d.asset("noise"), "file", "noise.png"), M, "/assets/0/file", "does not have the form"
    ),
    "long name": Case(lambda d: put(d.manifest, "name", "é" * 81), M, "/name", "at most 80 characters"),
    "no name": Case(lambda d: put(d.manifest, "name", ""), M, "/name", "at least 1 characters"),
}

# What only uzvfx checks.
MEANING: dict[str, Case] = {
    "file missing": Case(
        lambda d: put(d.files, "textures/noise.png", None),
        M,
        "/assets/0/file",
        "'textures/noise.png' is not in the package",
    ),
    "document missing": Case(lambda d: put(d.files, E, None), E, "", "is missing"),
    "not JSON": Case(lambda d: put(d.files, E, b'{\n "loop": maybe\n}'), E, "", "not valid JSON at line 2, column 10"),
    "field twice": Case(lambda d: put(d.files, E, b'{"loop": true, "loop": true}'), E, "", "not valid JSON at line 1"),
    "recipe with a wrong field": Case(
        lambda d: put(d.files, "recipe.json", b'{"template": "fire", "template_version": 1}'),
        "recipe.json",
        "",
        "'parameters' is missing",
    ),
    "wrong hash": Case(
        lambda d: put(d.asset("noise"), "sha256", "0" * 64),
        M,
        "/assets/0/sha256",
        "is not the hash of 'textures/noise.png'",
    ),
    "file nobody lists": Case(
        lambda d: put(d.files, "textures/extra.png", b""), "textures/extra.png", "", "is not listed"
    ),
    "file with a wrong name": Case(
        lambda d: put(d.files, "textures/Extra.png", b""), "textures/Extra.png", "", "only a-z"
    ),
    "asset id twice": Case(
        lambda d: put(d.asset("noise"), "id", "fire_ramp"), M, "/assets/1/id", "'fire_ramp' is used twice"
    ),
    "file listed twice": Case(
        lambda d: d.manifest["assets"].append(d.asset("noise") | {"id": "again"}),
        M,
        "/assets/13/file",
        "is listed twice",
    ),
    "an element of what is no spell": Case(
        lambda d: put(d.manifest, "group", "Fire"), M, "/group", "only Spells have an element"
    ),
    "category and id apart": Case(
        lambda d: put(d.manifest, "category", "Spells"), M, "/id", "must begin with 'spells/'"
    ),
    "licence without author": Case(
        lambda d: put(d.asset("noise")["origin"], "license", "CC-BY-4.0"), M, "/assets/0/origin", "requires 'author'"
    ),
    "data as colour": Case(
        lambda d: put(d.asset("noise"), "color_space", "srgb"), M, "/assets/0/color_space", "is data"
    ),
    "channel that is not there": Case(
        lambda d: put(d.asset("noise")["channels"], "a", "mask"), M, "/assets/0/channels/a", "has no channel 'a'"
    ),
    "not a PNG": Case(lambda d: d.replace("noise", b"GIF89a"), "textures/noise.png", "", "is not a PNG file"),
    "not a GLB": Case(
        lambda d: d.replace("coal_bed", b"glTF\2\0\0\0\xff\0\0\0"), "models/coal_bed.glb", "", "is not a GLB file"
    ),
    "frames that do not divide": Case(
        lambda d: flipbook(d, columns=3, frames=12), M, "/assets/0", "do not divide into 3x4 frames"
    ),
    "more frames than places": Case(
        lambda d: flipbook(d, frames=17), M, "/assets/0/frames", "more frames than columns x rows"
    ),
    "shader that reads a file": Case(
        lambda d: d.replace("layer.opacity", b'#inc\\\nlude "C:/secret"\n' + SHADER),
        "shaders/opacity.hlsl",
        "",
        "the word 'include'",
    ),
    "shader that takes a resource": Case(
        lambda d: d.replace("layer.opacity", SHADER + b"// ResourceDescriptorHeap[0]\n"),
        "shaders/opacity.hlsl",
        "",
        "'ResourceDescriptorHeap'",
    ),
    "shader without its function": Case(
        lambda d: put(d.asset("layer.opacity"), "function", "Fade"), "shaders/opacity.hlsl", "", "'void Fade(...)'"
    ),
    "shader too long": Case(
        lambda d: d.replace("layer.opacity", SHADER * 1200), "shaders/opacity.hlsl", "", "larger than 64 KiB"
    ),
    "shader with odd characters": Case(
        lambda d: d.replace("layer.opacity", SHADER + "// é".encode()), "shaders/opacity.hlsl", "", "plain ASCII"
    ),
    "range backwards": Case(
        lambda d: put(d.emitter("smoke"), "life", {"random": [2, 1]}),
        E,
        "/emitters/1/life/random",
        "smallest to the largest",
    ),
    "vector range backwards": Case(
        lambda d: put(d.emitter("smoke")["init"], "position", {"random": [[0, 5, 0], [1, 4, 1]]}),
        E,
        "/emitters/1/init/position/random",
        "smallest",
    ),
    "number beyond a GPU": Case(
        lambda d: put(d.emitter("embers")["simulate"][0], "value", [0, 0, -1e300]),
        E,
        "/emitters/4/simulate/0/value/2",
        "is beyond 1e+09",
    ),
    "negative life by a curve": Case(negative_curve, E, "/emitters/1/life/curve", "the curve 'grow' goes below 0"),
    "negative life by a parameter": Case(
        negative_parameter, E, "/emitters/1/life/parameter", "the parameter 'intensity' can go below 0"
    ),
    "no such curve": Case(
        lambda d: put(d.emitter("smoke"), "life", {"curve": "none"}),
        E,
        "/emitters/1/life/curve",
        "no curve is called 'none'",
    ),
    "curve of colours as a number": Case(
        lambda d: put(d.emitter("smoke"), "life", {"curve": "cooling"}),
        E,
        "/emitters/1/life/curve",
        "has 3 values per key, and 1 are needed",
    ),
    "no such parameter": Case(
        lambda d: put(d.emitter("smoke"), "life", {"parameter": "none"}),
        E,
        "/emitters/1/life/parameter",
        "no parameter is called 'none'",
    ),
    "colour as a number": Case(
        lambda d: put(d.emitter("smoke"), "life", {"parameter": "tint"}),
        E,
        "/emitters/1/life/parameter",
        "is a color, which does not fit",
    ),
    "no such attachment": Case(
        lambda d: put(d.emitter("smoke")["init"], "position", {"attachment": "hand"}),
        E,
        "/emitters/1/init/position/attachment",
        "'hand'",
    ),
    "no such phase": Case(
        lambda d: put(d.emitter("smoke"), "phase", "cast"), E, "/emitters/1/phase", "no phase is called 'cast'"
    ),
    "no such material": Case(
        lambda d: put(d.emitter("smoke")["render"][0], "material", "fog"), E, "/emitters/1/render/0/material", "'fog'"
    ),
    "no such asset": Case(
        lambda d: put(d.emitter("coals")["render"][0], "mesh", "rock"),
        E,
        "/emitters/0/render/0/mesh",
        "has the id 'rock'",
    ),
    "asset of another kind": Case(
        lambda d: put(d.emitter("coals")["render"][0], "mesh", "noise"),
        E,
        "/emitters/0/render/0/mesh",
        "'noise' is a texture, not a mesh",
    ),
    "layers out of order": Case(
        lambda d: d.layers("ember").reverse(), E, "/materials/ember/layers/1", "stage shape, which comes before fade"
    ),
    "layer without an input": Case(
        lambda d: d.layers("ember")[0]["inputs"].pop("power"),
        E,
        "/materials/ember/layers/0/inputs",
        "'power' is missing",
    ),
    "layer with an unknown input": Case(
        lambda d: put(d.layers("ember")[0]["inputs"], "size", 1),
        E,
        "/materials/ember/layers/0/inputs/size",
        "has no input with this name",
    ),
    "input of the wrong size": Case(
        lambda d: put(d.layers("ember")[0]["inputs"], "stretch", 1),
        E,
        "/materials/ember/layers/0/inputs/stretch",
        "must have 2 values, not 1",
    ),
    "texture as a number": Case(
        lambda d: put(d.layers("ember")[0]["inputs"], "power", {"texture": "noise"}),
        E,
        "/materials/ember/layers/0/inputs/power",
        "not a texture",
    ),
    "texture without its channel": Case(
        lambda d: put(d.layers("smoke")[1]["inputs"], "map", {"texture": "noise"}),
        E,
        "/materials/smoke/layers/1/inputs/map",
        '"channel": name',
    ),
    "channel nobody declared": Case(
        lambda d: put(d.layers("smoke")[1]["inputs"]["map"], "channel", "density"),
        E,
        "/materials/smoke/layers/1/inputs/map",
        "no channel called",
    ),
    "decal that hides": Case(
        masked_decal,
        E,
        "/emitters/1/render/1/material",
        "a decal cannot be masked",
    ),
    "volume that hides": Case(
        solid_volume,
        E,
        "/emitters/1/render/1/material",
        "a volume cannot be solid",
    ),
    "texture where a flipbook is needed": Case(
        lambda d: put(d.asset(d.layers("smoke")[1]["layer"])["inputs"][0], "type", "flipbook"),
        E,
        "/materials/coals/layers/1/inputs/map",
        "is a texture, not a flipbook",
    ),
    "texture where a whole flipbook is needed": Case(
        texture_for_a_book,
        E,
        "/materials/coals/layers/1/inputs/map",
        "is a texture, not a flipbook",
    ),
    "one channel where a whole flipbook is needed": Case(
        lambda d: put(d.asset(d.layers("smoke")[1]["layer"])["inputs"][0], "type", "book"),
        E,
        "/materials/coals/layers/1/inputs/map",
        'must be {"texture": id}',
    ),
    "input by a missing curve": Case(
        lambda d: put(d.layers("smoke")[4]["inputs"], "value", {"curve": "none"}),
        E,
        "/materials/smoke/layers/4/inputs/value",
        "no curve",
    ),
    "box inside out": Case(
        lambda d: put(d.effect["bounds"], "min", [0, 210, 0]), E, "/bounds", "min must be below max"
    ),
    "default out of range": Case(
        lambda d: put(d.effect["parameters"]["intensity"], "default", 9),
        E,
        "/parameters/intensity",
        "a default between",
    ),
    "keys of other sizes": Case(
        lambda d: d.effect["curves"]["grow"]["keys"][1].append(1), E, "/curves/grow/keys/1", "another number of values"
    ),
    "keys out of order": Case(
        lambda d: put(d.effect["curves"]["erode"]["keys"][1], 0, 0),
        E,
        "/curves/erode/keys/1",
        "not after the key before",
    ),
    "curve that ends early": Case(
        lambda d: put(d.effect["curves"]["grow"]["keys"][2], 0, 0.9), E, "/curves/grow/keys", "the last at time 1"
    ),
    "phase twice": Case(
        lambda d: d.effect["phases"].append(d.effect["phases"][0]), E, "/phases/1/id", "'burn' is used twice"
    ),
    "phase too long": Case(
        lambda d: put(d.effect["phases"][0], "duration", 5), E, "/phases/0", "ends after the duration"
    ),
    "emitter twice": Case(
        lambda d: put(d.emitter("flame_core"), "id", "heat"), E, "/emitters/5/id", "'heat' is used twice"
    ),
    "spawn after its phase": Case(
        lambda d: put(d.emitter("smoke")["spawn"], "delay", 4), E, "/emitters/1/spawn/delay", "not inside the phase"
    ),
    "born of nobody": Case(
        lambda d: put(d.emitter("smoke"), "spawn", {"from": "rocks", "at": "death", "count": 2}),
        E,
        "/emitters/1/spawn/from",
        "no emitter is called 'rocks'",
    ),
    "born of itself": Case(
        lambda d: put(d.emitter("smoke"), "spawn", {"from": "smoke", "at": "death", "count": 2}),
        E,
        "/emitters/1/spawn/from",
        "comes from another emitter itself",
    ),
    "born at a hit that never comes": Case(
        lambda d: put(d.emitter("smoke"), "spawn", {"from": "embers", "at": "hit", "count": 2}),
        E,
        "/emitters/1/spawn/from",
        "it has no module 'collide'",
    ),
    "born in another space": Case(
        lambda d: put(d.emitter("smoke"), "spawn", {"from": "coals", "at": "path", "rate": 2}),
        E,
        "/emitters/1/spawn/from",
        "has another space",
    ),
    "spawn longer than its phase": Case(
        lambda d: put(d.emitter("smoke")["spawn"], "duration", 4.5),
        E,
        "/emitters/1/spawn/duration",
        "ends after the phase",
    ),
    "ring inside out": Case(
        lambda d: put(d.emitter("embers")["init"]["shape"], "inner_radius", 21),
        E,
        "/emitters/4/init/shape/inner_radius",
        "larger than the radius",
    ),
    "tube larger than its ring": Case(
        lambda d: put(d.emitter("embers")["init"], "shape", {"kind": "torus", "radius": 10, "tube_radius": 11}),
        E,
        "/emitters/4/init/shape/tube_radius",
        "larger than the radius",
    ),
    "direction of zero": Case(
        lambda d: put(d.emitter("heat")["init"]["velocity"][0], "direction", [0, 0, 0]),
        E,
        "/emitters/5/init/velocity/0/direction",
        "no direction",
    ),
    "share of nothing": Case(
        lambda d: put(d.emitter("smoke"), "share", [{"parameter": "intensity", "none": 1}]),
        E,
        "/emitters/1/share/0",
        "none and all are the same value",
    ),
    "share of an unknown parameter": Case(
        lambda d: put(d.emitter("smoke"), "share", [{"parameter": "ice"}]),
        E,
        "/emitters/1/share/0/parameter",
        "no parameter is called 'ice'",
    ),
    "preview without its curve": Case(
        lambda d: put(d.effect["parameters"]["intensity"], "preview", "rises"),
        E,
        "/parameters/intensity/preview",
        "no curve is called 'rises'",
    ),
    "preview beyond the parameter": Case(
        lambda d: previewed(d, [0, 0], [1, 99]),
        E,
        "/parameters/intensity/preview",
        "goes to 99, which is not between min and max",
    ),
    "preview of three values": Case(
        lambda d: previewed(d, [0, 1, 1, 1], [1, 1, 1, 1]),
        E,
        "/parameters/intensity/preview",
        "has 3 values per key, and 1 are needed",
    ),
    "born on an unknown mesh": Case(
        lambda d: put(d.emitter("embers")["init"], "shape", {"kind": "surface", "mesh": "beast"}),
        E,
        "/emitters/4/init/shape/mesh",
        "no asset of manifest.json has the id 'beast'",
    ),
    "born of what is not there": Case(
        born_of_a_stand_in, E, "/emitters/1/spawn/from", "only stands in for something and is not in the game"
    ),
    "cover that hides the character": Case(
        solid_cover, E, "/emitters/0/render/0/material", "covers the character that carries the effect"
    ),
    "cover that is placed": Case(
        lambda d: cover(d, position=[0, 0, 9]), E, "/emitters/0/init/position", "cannot be placed"
    ),
    "cover that stays behind": Case(
        lambda d: put(cover(d), "space", "world"), E, "/emitters/0/space", "a cover moves with its character"
    ),
    "cover that moves": Case(moved_cover, E, "/emitters/0/simulate/0", "cannot be moved"),
    "cover and more": Case(cover_with_a_sprite, E, "/emitters/0/render", "needs an emitter of its own"),
    "gameplay turned off": Case(
        lambda d: put(d.emitter("smoke"), "importance", "gameplay"), E, "/tiers/low/disable/1", "must always show"
    ),
    "tier without its material": Case(
        lambda d: put(d.effect["tiers"]["low"], "materials", {"fog": "smoke"}),
        E,
        "/tiers/low/materials/fog",
        "no material is called 'fog'",
    ),
}


def fits_the_standard(draft: Draft) -> bool:
    for name, document in (("manifest", draft.manifest), ("effect", draft.effect)):
        schema = json.loads((ROOT / "schemas" / f"{name}.schema.json").read_bytes())
        if not jsonschema.Draft202012Validator(schema).is_valid(document):
            return False
    return True


Answer = tuple[Draft, dict[str, Any]]


@pytest.fixture(scope="module")
def answers(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, Future[Answer]]]:
    """The report of every case. Each one is a process, so they run side by side."""
    folder = tmp_path_factory.mktemp("broken")

    def answer(number: int, case: Case) -> Answer:
        draft = Draft()
        case.change(draft)
        return draft, report("validate", draft.write(folder / str(number)), status=2)

    with ThreadPoolExecutor(8) as pool:
        yield {name: pool.submit(answer, i, case) for i, (name, case) in enumerate((SCHEMA | MEANING).items())}


def test_no_case_hides_another() -> None:
    assert not SCHEMA.keys() & MEANING.keys()


@pytest.mark.parametrize("name", [*SCHEMA, *MEANING])
def test_a_broken_rule_is_reported_at_its_field(name: str, answers: dict[str, Future[Answer]]) -> None:
    case = SCHEMA.get(name) or MEANING[name]
    draft, content = answers[name].result()
    errors = content["errors"]
    assert (errors[0]["file"], errors[0]["path"]) == (case.file, case.path), errors
    assert case.message in errors[0]["message"], errors
    assert fits_the_standard(draft) == (name in MEANING)


@pytest.mark.parametrize(
    ("change", "path", "message"),
    [
        (
            lambda d: put(d.emitter("embers"), "spawn", {"count": 120}),
            "/emitters/4/spawn/count",
            "120 particles in one frame",
        ),
        (lambda d: put(d.emitter("embers"), "spawn", {"rate": 300}), "/emitters", "particles at once"),
        (lambda d: put(d.effect["curves"], "spare", d.effect["curves"]["grow"]), "/curves/spare", "nothing uses it"),
        (lambda d: d.effect["emitters"].pop(0), "/assets", "nothing uses 'coal_bed'"),
    ],
)
def test_what_is_allowed_but_unusual_is_a_warning(
    change: Callable[[Draft], object], path: str, message: str, tmp_path: Path
) -> None:
    draft = Draft()
    change(draft)
    warnings = report("validate", draft.write(tmp_path / "unusual"))["warnings"]
    assert any(w["path"] == path and message in w["message"] for w in warnings), warnings


def test_what_stands_in_for_the_game_is_not_counted(tmp_path: Path) -> None:
    draft = Draft()
    draft.emitter("embers").update(stand_in=True, spawn={"rate": 300})
    assert "at once" not in str(report("validate", draft.write(tmp_path / "stand-in"))["warnings"])


def test_other_forms_of_the_format_are_accepted(tmp_path: Path) -> None:
    """What the brazier does not use: events, ribbons, decals, ranges of vectors, a flipbook, a recipe."""
    draft = Draft()
    flipbook(draft)
    draft.effect["phases"].append({"id": "hit", "kind": "impact", "start": {"event": "landed"}, "duration": 0.5})
    draft.effect["emitters"] += [
        {
            "id": "trail",
            "phase": "hit",
            "importance": "gameplay",
            "space": "world",
            "spawn": {"count": {"random": [4, 9]}, "delay": 0.1},
            "life": {"parameter": "intensity"},
            "init": {
                "shape": {"kind": "line", "from": [0, 0, 0], "to": {"attachment": "bowl"}},
                "position": {"random": [[-5, -5, 0], [5, 5, 0]]},
                "size": {"parameter": "intensity"},
            },
            "simulate": [
                {"module": "vortex", "center": [0, 0, 0], "axis": [0, 0, 1], "strength": 90},
                {"module": "attract", "target": {"attachment": "bowl"}, "strength": -20},
                {"module": "limit_speed", "value": 300},
                {"module": "scale_opacity", "value": {"curve": "breathe"}},
            ],
            "render": [
                {"kind": "ribbon", "material": "flame", "tile_length": 60},
                {"kind": "decal", "material": "coals", "depth": 20},
            ],
        }
    ]
    draft.files["recipe.json"] = (
        b'{"template": "fire-loop", "template_version": 1, "parameters": {"size": "large", "heat": 0.9}}'
    )
    folder = draft.write(tmp_path / "other")
    assert report("validate", folder)["errors"] == []
    assert report("inspect", folder)["effect"]["phases"] == ["burn", "hit"]
    assert fits_the_standard(draft)
