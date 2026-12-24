"""What the sources of the library are written with: short words for the values, layers and curves of an effect."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

Json = dict[str, Any]


@dataclass(frozen=True)
class Sample:
    name: str
    category: str
    tags: list[str]
    effect: Json
    importance: str = "cosmetic"
    group: str = ""  # of Spells: Lightning, Fire, Ice, Chaos, Light or Poison


def gathered(
    name: str,
    tags: list[str],
    duration: float,
    seed: int,
    bounds: tuple[Sequence[float], Sequence[float]],
    phases: list[Json],
    emitters: list[Json],
    curves: Json,
    materials: Json,
    *,
    category: str = "Spells",
    group: str = "",
    loop: bool = False,
    parameters: Json | None = None,
) -> Sample:
    """A sample with only those of the materials and curves of its theme that it uses."""
    used = {renderer["material"] for each in emitters for renderer in each["render"] if "material" in renderer}
    chosen = {key: value for key, value in materials.items() if key in used}
    words = json.dumps([emitters, chosen])
    plays = {given.get("preview") for given in (parameters or {}).values()}
    effect = {
        "duration": duration,
        "loop": loop,
        "seed": seed,
        "bounds": {"min": list(bounds[0]), "max": list(bounds[1])},
        **({"parameters": parameters} if parameters else {}),
        "curves": {key: value for key, value in curves.items() if json.dumps(curve(key)) in words or key in plays},
        "phases": phases,
        "emitters": emitters,
        "materials": chosen,
    }
    return Sample(name, category, tags, effect, importance="gameplay", group=group)


# The stage of each layer of shaders/layers. Its function and inputs are read from the file.
STAGES = {
    "scroll": "coordinates",
    "wobble": "coordinates",
    "polar": "coordinates",
    "sample_channel": "source",
    "flipbook": "source",
    "smoke_book": "source",
    "fire_book": "source",
    "carved": "source",
    "skin": "source",
    "gloss": "source",
    "waves": "source",
    "lens": "source",
    "strike": "source",
    "wrap": "source",
    "relief": "source",
    "crawl": "source",
    "radial_mask": "shape",
    "mask": "shape",
    "sweep": "shape",
    "tear": "shape",
    "brand": "shape",
    "tail": "shape",
    "mist": "shape",
    "erosion": "shape",
    "spread": "shape",
    "bleed": "shape",
    "fresnel": "shape",
    "ramp": "color",
    "filament": "color",
    "burn": "color",
    "rim": "color",
    "seams": "color",
    "smoulder": "color",
    "rime": "color",
    "fester": "color",
    "opacity": "fade",
    "soft_depth": "fade",
    "coverage": "output",
    "clear": "output",
    "water": "output",
    "refraction": "output",
    "pull": "output",
}

# What the channels of each picture of library/textures hold. The ramps are not here: they are colours.
CHANNELS = {
    "smoke": {"r": "noise", "g": "noise_fine", "b": "edge", "a": "height"},
    "flame": {"r": "noise", "g": "noise_fine", "b": "edge"},
    "rings": {"r": "mask", "g": "edge", "b": "density"},
    "cracks": {"r": "edge", "g": "mask", "b": "density"},
    "drop": {"r": "mask"},
    "hide": {"r": "noise", "g": "edge", "b": "height", "a": "noise_fine"},
    "veins": {"r": "noise", "g": "edge", "b": "mask", "a": "noise_fine"},
    "foam": {"r": "edge", "g": "noise_fine"},
    "tongue": {"r": "mask"},
    "flow": {"r": "distort_x", "g": "distort_y"},
    "bolt": {"r": "edge", "g": "mask"},
    "arc": {"r": "edge", "g": "mask"},
    "web": {"r": "edge", "g": "mask"},
}
TILING = {"smoke", "flame", "flow", "foam", "hide", "veins"}
# The relief of a piece of library/models: "boulder" is its mesh, and "boulder_relief" the picture that goes on it.
RELIEF = "_relief"
RELIEF_CHANNELS = {"r": "normal_x", "g": "normal_y", "b": "light", "a": "height"}
# Its colour, and how it shines: "boulder_skin". "iron_skin" repeats, and is not of one piece.
SKIN = "_skin"
SKIN_CHANNELS = {"r": "red", "g": "green", "b": "blue", "a": "alpha"}
# Meshes that stand for the creature that carries an effect.
CARRIERS = {"ghoul"}
# The two sheets of a simulation: "fireball" and, with this at its end, how it is lit.
LIGHT = "_light"
SHEETS = {
    "": {"r": "temperature", "g": "density", "b": "motion_x", "a": "motion_y"},
    LIGHT: {"r": "normal_x", "g": "normal_y", "b": "light"},
}


def use(name: str, **inputs: Any) -> Json:
    return {"layer": f"layer.{name}", "inputs": inputs}


def read(texture: str, channel: str) -> Json:
    return use("sample_channel", map={"texture": texture, "channel": channel})


def chance(low: float, high: float) -> Json:
    return {"random": [low, high]}


def curve(name: str) -> Json:
    return {"curve": name}


def parameter(name: str) -> Json:
    return {"parameter": name}


def smooth(*keys: Sequence[float]) -> Json:
    return {"interpolation": "smooth", "keys": [list(key) for key in keys]}


def linear(*keys: Sequence[float]) -> Json:
    return {"interpolation": "linear", "keys": [list(key) for key in keys]}


def number(default: float, low: float, high: float, description: str, preview: str = "") -> Json:
    """A parameter. `preview` names a curve that the preview plays as the game would set it."""
    plays = {"preview": preview} if preview else {}
    return {"type": "float", "default": default, "min": low, "max": high, **plays, "description": description}


def share(name: str, none: float = 0, all_: float = 1) -> Json:
    """None of the particles where the parameter is `none`, and all of them where it is `all_`."""
    return {"parameter": name, "none": none, "all": all_}


def cone(direction: Sequence[float], angle: float, speed: Any) -> Json:
    return {"kind": "cone", "direction": direction, "angle": angle, "speed": speed}


def outward(speed: Any) -> Json:
    return {"kind": "outward", "speed": speed}


def noise(strength: float, scale: float, scroll: Sequence[float] | None = None) -> Json:
    return {"module": "curl_noise", "strength": strength, "scale": scale, "scroll": scroll or [0, 0, 0]}


def do(module: str, value: Any) -> Json:
    return {"module": module, "value": value}


def floor(bounce: float = 0, friction: float = 0, radius: float = 0) -> Json:
    return {"module": "collide", "bounce": bounce, "friction": friction, "radius": radius}


def born(leader: str, at: str, count: float, velocity: float = 0, color: bool = False) -> Json:
    """From each particle of another emitter: `count` at its `hit` or `death`, or that many a second on its `path`."""
    much = {"rate" if at == "path" else "count": count}
    return {"from": leader, "at": at, **much, "inherit_velocity": velocity, "inherit_color": color}


def emitter(
    name: str,
    phase: str,
    spawn: Json,
    life: Any,
    render: Json | list[Json],
    init: Json | None = None,
    simulate: list[Json] | None = None,
    space: str = "world",
    importance: str = "cosmetic",
    shares: list[Json] | None = None,
    stand_in: bool = False,
) -> Json:
    return {
        "id": name,
        "phase": phase,
        "importance": importance,
        **({"share": shares} if shares else {}),
        **({"stand_in": True} if stand_in else {}),
        "space": space,
        "spawn": spawn,
        "life": life,
        "init": init or {},
        "simulate": simulate or [],
        "render": render if isinstance(render, list) else [render],
    }


# For what is always there in a loop. With a rate of 0.5 and a life of 4 there are two at a time, and one comes while
# the other goes. A single one would jump when the loop starts again, because its chance changes.
STAY = linear([0, 0], [0.5, 1], [1, 0])


def sprite(material: str, **more: Any) -> Json:
    return {"kind": "sprite", "material": material, **more}


def glow(power: float = 2.0, soft: float = 12) -> Json:
    """A soft round light, for halos and small sparks. The colour of the particle gives its colour."""
    return {
        "blend": "additive",
        "layers": [use("radial_mask", stretch=[1, 1], power=power), use("soft_depth", distance=soft)],
    }


def bolt_material(
    core: Sequence[float], halo: Sequence[float], opacity: Any, *, rate: float = 24, book: str = "bolt"
) -> Json:
    """Lightning: "bolt" from end to end of a sprite twice as high as it is wide, "arc" with free ends, and "web" out of
    the middle, both square. With `rate` 0 it stays in its way."""
    layers = [use("strike", book={"texture": book}, rate=rate), use("filament", core=list(core), halo=list(halo))]
    return {"blend": "additive", "layers": [*layers, use("opacity", value=opacity), use("soft_depth", distance=6)]}


def drop_material(least: float = 0.2) -> Json:
    """Water in the air: a thin drop with its head in front, clear, with the light on it. It hides `least` of what is
    behind it: more for drops that are only a pixel wide."""
    return {
        "blend": "cover",
        "lighting": "lit",
        "layers": [
            use("lens", strength=0.95),
            use("gloss", least=0.72, most=0.72),
            use("mask", map={"texture": "drop", "channel": "mask"}, bend=0),
            use("soft_depth", distance=3),
            use("clear", least=least, foam=2, soft=0.1),
        ],
    }


def pool_material(tile: Sequence[float], speed: Sequence[float], *, deep: Sequence[float], clear: float) -> Json:
    """The surface of water, on the mesh `pool`. To loop without a jump, `speed` times the life has to be whole."""
    small, wide = [speed[1], speed[1]], {"texture": "smoke", "channel": "noise"}
    return {
        "blend": "cover",
        "lighting": "lit",
        "layers": [
            use("waves", map=wide, tile=list(tile), speed=list(speed), strength=0.012),
            use("waves", map={"texture": "smoke", "channel": "noise_fine"}, tile=[3, 1], speed=small, strength=0.01),
            use("gloss", least=0.85, most=0.85),
            use("water", deep=list(deep), clear=clear, foam=8),
        ],
    }


def lace_material(leave: Any) -> Json:
    """Foam that drifts away on water and opens into a net."""
    return {
        "blend": "alpha",
        "lighting": "lit",
        "layers": [
            use("scroll", tile=[0.7, 0.7], speed=[0, 0]),
            read("foam", "edge"),
            use("radial_mask", stretch=[1, 1], power=0.45),
            use("erosion", threshold=leave, softness=0.25),
            use("opacity", value=0.7),
        ],
    }


def mist_material(density: float, opacity: Any, *, tile: float = 2, speed: Sequence[float] = (0.03, 0.012)) -> Json:
    """Fog that lies on the ground, for a renderer `volume`."""
    noise = {"texture": "smoke", "channel": "noise"}
    layers = [
        use("mist", map=noise, density=density, tile=[tile, tile], speed=list(speed)),
        use("opacity", value=opacity),
    ]
    return {"blend": "cover", "lighting": "lit", "layers": layers}


def fall_material(tile: Sequence[float], turns: float, *, closed: float, torn: float, least: float = 0.25) -> Json:
    """Water that falls along the v of a mesh, which is the time: `turns` pictures a second. It is closed at the top and
    `torn` at the bottom."""
    wide, fine = {"texture": "smoke", "channel": "noise"}, {"texture": "flame", "channel": "noise_fine"}
    return {
        "blend": "cover",
        "lighting": "lit",
        "layers": [
            use("waves", map=wide, tile=list(tile), speed=[0, -turns], strength=0.02),
            use("waves", map=fine, tile=[2, tile[1] / 2], speed=[0, -turns / 2], strength=0.03),
            use("gloss", least=0.7, most=0.7),
            use("tear", **{"from": closed, "to": torn}, soft=0.16),
            use("soft_depth", distance=25),
            use("clear", least=least, foam=0.12, soft=0.4),
        ],
    }


def bent_material(tile: Sequence[float], turns: float, strength: float) -> Json:
    """What is seen through water that falls."""
    layers = [
        use("scroll", tile=list(tile), speed=[0, -turns]),
        read("flow", "distort_x"),
        use("refraction", strength=strength),
    ]
    return {"blend": "distort", "layers": layers}


def ripple_material(leave: Any) -> Json:
    """A ring that runs out on water or on a wet floor: only its slope shows, by the light on it."""
    height = {"texture": "rings", "channel": "edge"}
    return {
        "blend": "cover",
        "lighting": "lit",
        "layers": [
            use("waves", map=height, tile=[1, 1], speed=[0, 0], strength=0.06),
            use("gloss", least=0.8, most=0.8),
            use("mask", map=height, bend=0),
            use("opacity", value=leave),
            use("clear", least=0.1, foam=2, soft=0.1),
        ],
    }


def smoke_material(
    threshold: Any,
    opacity: Any,
    *,
    channel: str = "noise",
    tile: float = 0.55,
    speed: Sequence[float] | None = None,
    softness: float = 0.6,
    soft: float = 40,
    lighting: str = "lit",
) -> Json:
    """A cloud: noise eaten away over the life, round, soft where it meets the scene."""
    return {
        "blend": "alpha",
        "lighting": lighting,
        "layers": [
            use("scroll", tile=[tile, tile], speed=speed or [0.01, 0.03]),
            read("smoke", channel),
            use("radial_mask", stretch=[1, 1], power=0.8),
            use("erosion", threshold=threshold, softness=softness),
            use("opacity", value=opacity),
            use("soft_depth", distance=soft),
        ],
    }


def cracks_material(open_: Any, opacity: Any, *, lit: bool = False) -> Json:
    """Broken ground, for a decal: dark lines, or with `lit` the light that comes out of them. `open_` lets them run out
    from the middle: a large number shows only the middle, and 0 all of it."""
    layers = [
        use("mask", map={"texture": "cracks", "channel": "mask" if lit else "edge"}, bend=0),
        use("radial_mask", stretch=[1, 1], power=open_),
        use("opacity", value=opacity),
    ]
    return {"blend": "additive" if lit else "alpha", "layers": layers}


def book_material(
    book: str,
    thickness: Any,
    *,
    fire: Any = None,
    cooled: Any = 0,
    pace: float = 0.6,
    relief: float = 1.6,
    shade: float = 1,
    mirror: float = 1,
    soft: float = 40,
    lighting: str = "lit",
    ramp: str = "ramp_burn",
    edge: float = 0,
) -> Json:
    """Simulated smoke, thinned out by `thickness`. With `fire` it also burns, and `cooled` puts out the weak. `edge`
    fades what reaches the left and right border of its frame."""
    layers = [
        use(
            "smoke_book",
            book={"texture": book},
            light={"texture": book + LIGHT},
            mirror=mirror,
            pace=pace,
            thickness=thickness,
            relief=relief,
            shade=shade,
        )
    ]
    if edge > 0:
        layers.append(use("radial_mask", stretch=[1, 0.3], power=edge))
    if fire is not None:
        layers.append(use("burn", gradient={"texture": ramp}, intensity=fire, cooled=cooled))
    return {"blend": "cover", "lighting": lighting, "layers": [*layers, use("soft_depth", distance=soft)]}


def liquid_material(book: str, torn: Any, *, pace: float = 0.75) -> Json:
    """Something thick that is thrown, from a sheet of simulated drops: strands with a firm border, which shine. `torn`
    is how much of the thin parts is gone, from 0 to 0.35."""
    layers = [
        use(
            "smoke_book",
            book={"texture": book},
            light={"texture": book + LIGHT},
            mirror=1,
            pace=pace,
            thickness=0.45,
            relief=2,
            shade=0.4,
        ),
        use("erosion", threshold=torn, softness=0.14),
        use("soft_depth", distance=6),
    ]
    return {"blend": "cover", "lighting": "lit", "layers": layers}


def comet_material(thickness: Any, *, fire: Any = 16, cooled: Any = 0, ramp: str = "ramp_burn") -> Json:
    """Fire that flies, on the meshes `orbits` and `dart`: u runs to its head."""
    layers = [
        use(
            "smoke_book",
            book={"texture": "comet"},
            light={"texture": "comet" + LIGHT},
            mirror=0,
            pace=1,
            thickness=thickness,
            relief=1.4,
            shade=0.8,
        ),
        use("tail", cooled=0.82),
        use("burn", gradient={"texture": ramp}, intensity=fire, cooled=cooled),
        use("soft_depth", distance=12),
    ]
    return {"blend": "cover", "lighting": "lit", "layers": layers}


def stream_material(thickness: Any, *, shade: float = 0.9) -> Json:
    """White water that runs to its head, on the meshes `orbits`, `arc` and `dart`."""
    layers = [
        use(
            "smoke_book",
            book={"texture": "stream"},
            light={"texture": "stream" + LIGHT},
            mirror=0,
            pace=1,
            thickness=thickness,
            relief=1.5,
            shade=shade,
        ),
        use("tail", cooled=0),
        use("soft_depth", distance=8),
    ]
    return {"blend": "cover", "lighting": "lit", "layers": layers}


def soot_material(gone: Any, opacity: Any) -> Json:
    """Burnt ground, for a decal: black in the middle, torn at its border."""
    layers = [
        use("scroll", tile=[1.6, 1.6], speed=[0, 0]),
        read("smoke", "noise"),
        use("radial_mask", stretch=[1, 1], power=0.55),
        use("erosion", threshold=gone, softness=0.5),
        use("opacity", value=opacity),
    ]
    return {"blend": "alpha", "layers": layers}


def warning_material(ramp: str, opacity: Any, light: float) -> Json:
    """Where it will strike: a thin rim that smoulders, broken, on the ground."""
    layers = [
        use("scroll", tile=[2.2, 2.2], speed=[0.05, 0.03]),
        read("smoke", "noise"),
        use("mask", map={"texture": "rings", "channel": "edge"}, bend=0.02),
        use("erosion", threshold=0.5, softness=0.7),
        use("ramp", gradient={"texture": ramp}, intensity=light, offset=-0.22),
        use("opacity", value=opacity),
    ]
    return {"blend": "additive", "layers": layers}


def drawn_material(opacity: Any, *, arms: int = 7, inwards: float = 0.55, twist: float = 0.1) -> Json:
    """Dust that is drawn over the ground to the middle, on a sprite that lies there."""
    layers = [
        use("polar", tile=[arms, 0.5], speed=[0, inwards], twist=twist),
        read("smoke", "noise"),
        use("radial_mask", stretch=[1, 1], power=0.8),
        use("erosion", threshold=0.34, softness=0.8),
        use("opacity", value=opacity),
    ]
    return {"blend": "alpha", "lighting": "lit", "layers": layers}


def coals_material(cold: Any, light: float) -> Json:
    """A bed of embers on the ground, hot in the middle. Raise `cold` from 0 to above 1 to put it out."""
    layers = [
        use("scroll", tile=[2.4, 2.4], speed=[0.012, 0.02]),
        read("smoke", "noise_fine"),
        use("radial_mask", stretch=[1, 1], power=0.9),
        use("erosion", threshold=cold, softness=0.9),
        use("ramp", gradient={"texture": "ramp_burn"}, intensity=light, offset=-0.06),
        use("soft_depth", distance=6),
    ]
    return {"blend": "additive", "layers": layers}


def iron_material(head: Any, cold: Any, light: float) -> Json:
    """Old iron, on the mesh `chains`: it comes out of the ground up to `head`, and glows from the ring outwards when
    `cold` falls from 1 to 0."""
    layers = [
        use("scroll", tile=[14, 1], speed=[0, 0]),
        read("smoke", "noise_fine"),
        use("skin", map={"texture": "iron" + SKIN}, strength=1, shine=1, bump=5),
        use("sweep", head=head, tail=100, thin=0.01),
        use("tail", cooled=1.6),
        use("burn", gradient={"texture": "ramp_burn"}, intensity=light, cooled=cold),
    ]
    return {"blend": "masked", "lighting": "lit", "layers": layers}


def carved_material(
    piece: str,
    *,
    seams: Sequence[float] | None = None,
    level: Any = 0.12,
    flicker: float = 0.3,
    rim: Sequence[float] | None = None,
    inside: float = 0,
    hollow: float = 0.85,
    shine: float = 1,
) -> Json:
    """A piece of library/models in the colour of its particle. `seams` is a light out of its cracks up to the height
    `level`, and `rim` one at its edges, with the share `inside` of it on all that stands out. `shine` is
    how much of its own shine it has: more when it is wet."""
    layers = [use("carved", maps={"texture": piece + RELIEF}, strength=1, hollow=hollow)]
    layers.append(use("skin", map={"texture": piece + SKIN}, strength=1, shine=shine, bump=3))
    if seams is not None:
        layers.append(use("seams", color=list(seams), level=level, soft=0.22, flicker=flicker))
    if rim is not None:
        layers.append(use("rim", color=list(rim), power=2.5, inside=inside))
    return {"blend": "solid", "lighting": "lit", "two_sided": False, "layers": layers}
