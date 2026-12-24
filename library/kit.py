"""What the sources of the library are written with: short words for the values, layers and curves of an effect."""

from __future__ import annotations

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


# The stage of each layer of shaders/layers. Its function and inputs are read from the file.
STAGES = {
    "scroll": "coordinates",
    "wobble": "coordinates",
    "sample_channel": "source",
    "flipbook": "source",
    "radial_mask": "shape",
    "mask": "shape",
    "erosion": "shape",
    "fresnel": "shape",
    "ramp": "color",
    "opacity": "fade",
    "soft_depth": "fade",
    "coverage": "output",
    "refraction": "output",
}

# What the channels of each picture of library/textures hold. The ramps are not here: they are colours.
CHANNELS = {
    "smoke": {"r": "noise", "g": "noise_fine", "b": "edge", "a": "height"},
    "flame": {"r": "noise", "g": "noise_fine", "b": "edge"},
    "rings": {"r": "mask", "g": "edge", "b": "density"},
    "drop": {"r": "mask"},
    "tongue": {"r": "mask"},
    "flow": {"r": "distort_x", "g": "distort_y"},
}
TILING = {"smoke", "flame", "flow"}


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


def number(default: float, low: float, high: float, description: str) -> Json:
    return {"type": "float", "default": default, "min": low, "max": high, "description": description}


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
) -> Json:
    return {
        "id": name,
        "phase": phase,
        "importance": importance,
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


def drop_material() -> Json:
    """Water in the air: a thin drop with its head in front."""
    return {
        "blend": "alpha",
        "layers": [use("mask", map={"texture": "drop", "channel": "mask"}, bend=0), use("soft_depth", distance=3)],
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
