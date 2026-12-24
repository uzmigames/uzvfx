"""What the spells of lightning share: how it jumps, what it does to the ground, and its colours.

Lightning is a line so thin that only its light is wide. A stroke keeps its way, and only its strength changes: a faint
leader, a moment of white, two or three weaker strokes, and a glow that dies. What lasts is what it did: branches burnt
into the stone, coals in them, smoke.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from typing import Any

from library.kit import (
    Json,
    Sample,
    bolt_material,
    book_material,
    carved_material,
    chance,
    cone,
    curve,
    do,
    emitter,
    floor,
    glow,
    linear,
    outward,
    smooth,
    sprite,
    use,
)

UP = [0, 0, 1]
GRAVITY = do("acceleration", [0, 0, -980])
PALE, AMBER = [0.62, 0.75, 1], [30, 10, 2]  # of a lamp, and of glowing metal
CORE, HALO = [17, 18.5, 22], [0.63, 0.82, 1.25]
SMOKE, DUST, STONE = [0.11, 0.105, 0.1], [0.33, 0.3, 0.27], [0.26, 0.24, 0.22]

CURVES: Json = {
    # Of a stroke, over its life: leader, white, and what strikes again.
    "stroke": linear(
        [0, 0.01],
        [0.09, 0.025],
        [0.1, 1.5],
        [0.17, 0.8],
        [0.24, 0.1],
        [0.3, 0.06],
        [0.32, 1],
        [0.4, 0.2],
        [0.5, 0.05],
        [0.52, 0.5],
        [0.62, 0.04],
        [0.7, 0],
        [1, 0],
    ),
    "stroke_lamp": linear(
        [0, 3], [0.1, 6], [0.12, 260], [0.2, 60], [0.3, 14], [0.32, 150], [0.42, 16], [0.52, 60], [0.7, 4], [1, 0]
    ),
    "afterglow": smooth([0, 0], [0.12, 0.9], [0.5, 0.35], [1, 0]),
    # Of what crawls and clings: it jumps to another way all the time.
    "cling": linear([0, 0], [0.12, 1], [0.4, 0.5], [0.5, 1.1], [0.7, 0.4], [1, 0]),
    "grow": smooth([0, 0.3], [0.03, 0.9], [0.06, 1], [1, 1]),
    # Of the figure that it burns into the floor, over some seconds: its light, the black branches, their coals.
    "figure": linear([0, 1.6], [0.02, 1.1], [0.035, 0.2], [0.05, 0.9], [0.075, 0.15], [0.1, 0.45], [0.14, 0], [1, 0]),
    "scorched": smooth([0, 0], [0.04, 0.9], [0.75, 0.8], [1, 0]),
    "cooling_veins": smooth([0, 0.2], [0.15, 0.12], [0.6, -0.12], [1, -0.95]),
    "cooling": smooth([0, 1, 1, 1], [0.4, 1, 0.5, 0.22], [1, 0.22, 0.03, 0.01]),
    "whole": smooth([0, 1], [0.8, 1], [1, 0]),
    "thin": smooth([0, 0.9], [0.3, 0.6], [1, 0]),
    "roll": smooth([0, 0.5], [0.25, 1], [1, 1.6]),
    "front": smooth([0, 0.4], [0.2, 0.62], [0.5, 0.4], [1, 0]),
    "snap": linear([0, 1], [0.3, 0.7], [1, 0]),
}

MATERIALS: Json = {
    "stroke": bolt_material(CORE, HALO, curve("stroke"), rate=0),
    # The same line as the stroke of the same particle, while it dies.
    "afterglow": bolt_material([0.9, 0.62, 0.55], [0.032, 0.038, 0.06], curve("afterglow"), rate=0),
    "cling": bolt_material([9, 10, 13], [0.28, 0.36, 0.55], curve("cling"), rate=22, book="arc"),
    "figure": bolt_material([11, 12.5, 16], [0.45, 0.58, 0.9], curve("figure"), rate=0, book="web"),
    "scorch": {
        "blend": "alpha",
        "layers": [
            use("strike", book={"texture": "web"}, rate=0),
            use("brand", line_part=1.5, around=2.2),
            use("filament", core=[0.004, 0.004, 0.004], halo=[0.006, 0.0055, 0.005]),
            use("opacity", value=curve("scorched")),
        ],
    },
    "veins": {
        "blend": "additive",
        "layers": [
            use("strike", book={"texture": "web"}, rate=0),
            use("brand", line_part=3, around=0),
            use("ramp", gradient={"texture": "ramp_burn"}, intensity=16, offset=curve("cooling_veins")),
            use("soft_depth", distance=6),
        ],
    },
    "spark": glow(1.4, 4),
    "flash": glow(3, 60),
    "smoke": book_material("puff", curve("thin"), pace=0.62, soft=50),
    "wave": book_material("shock", curve("front"), pace=0.62, relief=1.8, shade=0.4, soft=12),
    "splinter": carved_material("splinter"),
    "slab": carved_material("slab"),
    "boulder": carved_material("boulder"),
}


def lamp(name: str, phase: str, life: float, bright: str, at: Sequence[float], radius: float, delay: float = 0) -> Json:
    return emitter(
        name,
        phase,
        {"count": 1, "delay": delay},
        life,
        {"kind": "light", "color": PALE, "intensity": curve(bright), "radius": radius},
        {"position": list(at)},
        importance="important",
    )


def jump(
    name: str,
    phase: str,
    a: Sequence[float],
    b: Sequence[float],
    width: Any,
    life: Any,
    count: int = 1,
    delay: float = 0,
) -> Json:
    """Strokes from one place to another."""
    way = [q - p for p, q in zip(a, b, strict=True)]
    return emitter(
        name,
        phase,
        {"count": count, "delay": delay},
        life,
        [sprite(what, facing="velocity", pivot=[0.5, 0], sort="none") for what in ("stroke", "afterglow")],
        {"position": list(a), "velocity": [cone(way, 0, 1)], "size": {"width": width, "height": math.hypot(*way)}},
        importance="gameplay",
    )


def crawl(name: str, phase: str, spawn: Json, where: Json, size: tuple[float, float], life: Any, init: Json) -> Json:
    """Short discharges with free ends, over the ground or in the air."""
    return emitter(
        name,
        phase,
        spawn,
        life,
        sprite("cling", facing=init.pop("facing", "ground"), sort="none"),
        {"shape": where, "size": chance(*size), "opacity": chance(0.35, 1), **init},
        importance="important",
    )


def burn(name: str, phase: str, spawn: Json, size: Any, life: Any, init: Json) -> Json:
    """The figure that a stroke leaves where it meets the floor: light, then black branches with coals in them."""
    return emitter(
        name,
        phase,
        spawn,
        life,
        [
            sprite("figure", facing="ground", sort="none"),
            sprite("veins", facing="ground", sort="none"),
            {"kind": "decal", "material": "scorch", "depth": 24},
        ],
        {"position": [0, 0, 3], "size": size, "rotation": chance(0, 360), **init},
        [do("scale_size", curve("grow"))],
        importance="important",
    )


def sparks(
    name: str, phase: str, spawn: Json, fast: tuple[float, float], angle: float, init: Json, way: Any = None
) -> Json:
    """Drops of glowing metal and stone."""
    return emitter(
        name,
        phase,
        spawn,
        chance(0.4, 1.2),
        sprite("spark", facing="velocity", stretch=0.04, sort="none"),
        {"velocity": [cone(way or UP, angle, chance(*fast))], "size": chance(1.3, 3.2), "color": AMBER, **init},
        [GRAVITY, do("drag", 1.1), do("scale_color", curve("cooling")), floor(0.42, 0.3, 1)],
    )


def puffs(name: str, phase: str, spawn: Json, size: tuple[float, float], out: tuple[float, float], init: Json) -> Json:
    """Dust and smoke that a stroke drives away."""
    return emitter(
        name,
        phase,
        spawn,
        chance(1, 2),
        sprite("smoke"),
        {
            "velocity": [outward(chance(*out)), cone([0.1, 0, 1], 20, chance(20, 160))],
            "size": chance(*size),
            "rotation": chance(-180, 180),
            "color": SMOKE,
            **init,
        },
        [do("drag", 3), do("spin", chance(-30, 30)), do("scale_size", curve("roll"))],
    )


def burst(
    name: str, phase: str, spawn: Json, size: tuple[float, float], way: Sequence[float], angle: float, init: Json
) -> Json:
    """Strokes with a free end that leave one place, within `angle` of a direction."""
    return emitter(
        name,
        phase,
        spawn,
        chance(0.09, 0.26),
        sprite("cling", facing="velocity", pivot=[0.5, 0.04], sort="none"),
        {"velocity": [cone(way, angle, 1)], "size": chance(*size), "opacity": chance(0.4, 1), **init},
        importance="important",
    )


def chips(
    name: str, phase: str, spawn: Json, mesh: str, scale: tuple[float, float], up: tuple[float, float], init: Json
) -> Json:
    """Pieces of the floor that jump."""
    return emitter(
        name,
        phase,
        spawn,
        chance(1.2, 2.2),
        {"kind": "mesh", "mesh": mesh, "material": mesh},
        {
            "velocity": [outward(chance(90, 420)), cone(UP, 26, chance(*up))],
            "scale": chance(*scale),
            "orientation": {"random": [[0, 0, 0], [360, 360, 360]]},
            "color": STONE,
            **init,
        },
        [GRAVITY, do("spin", chance(-520, 520)), do("scale_size", curve("whole")), floor(0.28, 0.5, 6)],
        importance="important",
    )


def spell(
    name: str,
    tags: list[str],
    duration: float,
    seed: int,
    bounds: tuple[Sequence[float], Sequence[float]],
    phases: list[Json],
    emitters: list[Json],
    curves: Json | None = None,
    materials: Json | None = None,
    loop: bool = False,
) -> Sample:
    """A sample of this theme, with those of the materials and curves above that it uses."""
    every = {**MATERIALS, **(materials or {})}
    used = {renderer["material"] for each in emitters for renderer in each["render"] if "material" in renderer}
    chosen = {key: every[key] for key in every if key in used}
    words = json.dumps([emitters, chosen])
    known = {**CURVES, **(curves or {})}
    effect = {
        "duration": duration,
        "loop": loop,
        "seed": seed,
        "bounds": {"min": list(bounds[0]), "max": list(bounds[1])},
        "curves": {key: known[key] for key in known if json.dumps(curve(key)) in words},
        "phases": phases,
        "emitters": emitters,
        "materials": chosen,
    }
    return Sample(name, "Spells", ["lightning", *tags], effect, importance="gameplay", group="Lightning")
