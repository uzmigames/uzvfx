"""Effects to compare an engine with our simulator: each emitter has one thing to show.

    python -m tests.fixtures.conformance <folder>

They are made from the files of the variety. In the first one the timed phases and each event become a system of their
own; the last two are loops. Emitters whose name ends in _many have so many particles that the GPU simulates them.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from tests.fixtures import variety

MANY = 400
SOME, OTHERS = [{"parameter": "heat"}], [{"parameter": "heat", "none": 1, "all": 0.2}]  # 0.6 and 0.5
NONE = [{"parameter": "heat", "none": 1, "all": 2}]
DRIFT = 200


def emitter(name: str, phase: str, renderer: dict[str, Any] | None = None, **values: Any) -> dict[str, Any]:
    return {
        "id": name,
        "phase": phase,
        "importance": "cosmetic",
        "space": "world",
        "spawn": {"count": 1},
        "life": 1.2,
        "render": [renderer or {"kind": "sprite", "material": "puff"}],
        **values,
    }


def upward(speed: Any) -> dict[str, Any]:
    return {"kind": "cone", "direction": [0, 0, 1], "speed": speed}


def moving() -> list[dict[str, Any]]:
    """The timed phase: forces, one particle each, and what a rate emits."""
    aside = {"position": [60, 0, 40]}
    return [
        emitter(
            "forces",
            "main",
            init={
                "velocity": [{"kind": "cone", "direction": [1, 0, 1], "speed": 300}],
                "position": {"attachment": "hand"},
            },
            simulate=[
                {"module": "acceleration", "value": [0, 0, -400]},
                {"module": "drag", "value": {"curve": "grow"}},
                {"module": "limit_speed", "value": 220},
            ],
        ),
        emitter(
            "vortex",
            "main",
            space="local",
            init={**aside, "velocity": [upward(30)]},
            simulate=[{"module": "vortex", "center": [10, 0, 0], "axis": [0, 0, 1], "strength": 200}],
        ),
        emitter(
            "attract",
            "main",
            init=aside,
            simulate=[{"module": "attract", "target": [0, 50, 160], "strength": 250}],
        ),
        emitter(
            "bounce",
            "main",
            {"kind": "mesh", "mesh": "coal_bed", "material": "rock"},
            init={
                "scale": 2,
                "position": [0, 0, 60],
                "velocity": [{"kind": "cone", "direction": [1, 1, 0], "speed": 200}],
            },
            simulate=[
                {"module": "collide", "height": 5, "radius": 4, "bounce": 0.6, "friction": 0.2},
                {"module": "acceleration", "value": [0, 0, -980]},
                {"module": "spin", "value": 200},
                {"module": "scale_size", "value": {"curve": "grow"}},
            ],
        ),
        emitter(
            "slide",
            "main",
            space="local",
            init={"position": [0, 0, 20], "velocity": [{"kind": "cone", "direction": [0, 1, 0], "speed": 250}]},
            simulate=[{"module": "acceleration", "value": [0, 0, -980]}, {"module": "collide", "friction": 0.3}],
        ),
        emitter(
            "late",
            "late",
            spawn={"rate": {"curve": "rates"}},
            life=0.5,
            init={"position": {"curve": "sweep"}},
        ),
        emitter("early", "main", spawn={"rate": 30}, life=0.3),
        emitter("tardy", "main", spawn={"count": 1, "delay": 0.1}, life=0.5),
    ]


def families() -> list[dict[str, Any]]:
    """What comes from the particles of another emitter: at a hit, at the end and along the way."""
    aside = {"kind": "cone", "direction": [1, 0, 1], "angle": 50, "speed": {"random": [40, 120]}}
    return [
        emitter(
            "hail",
            "main",
            spawn={"count": {"random": [4, 7]}, "delay": 0.05},
            life={"random": [0.5, 0.8]},
            init={
                "shape": {"kind": "sphere", "radius": 30},
                "position": [0, 0, 70],
                "velocity": [aside],
                "scale": {"random": [1, 2]},
                "color": {"random": [[0, 0, 0], [1, 2, 3]]},
            },
            simulate=[
                {"module": "acceleration", "value": [0, 0, -980]},
                {"module": "drag", "value": {"random": [0, 1]}},
                {"module": "limit_speed", "value": {"curve": "limits"}},
                {"module": "collide", "bounce": 0.5, "friction": 0.2, "radius": 3},
                {"module": "scale_size", "value": {"curve": "grow"}},
            ],
        ),
        emitter(
            "splash",
            "main",
            spawn={"from": "hail", "at": "hit", "count": 3, "inherit_velocity": 0.4},
            life={"random": [0.2, 0.4]},
            init={"position": [0, 0, 3], "velocity": [aside], "size": {"random": [4, 9]}},
            simulate=[
                {"module": "acceleration", "value": [0, 0, -400]},
                {"module": "limit_speed", "value": 90},
                {"module": "scale_size", "value": {"curve": "grow"}},
            ],
        ),
        emitter(
            "wreck",
            "main",
            {"kind": "mesh", "mesh": "coal_bed", "material": "rock"},
            spawn={"from": "hail", "at": "death", "count": 2, "inherit_velocity": 0.5, "inherit_color": True},
            life=0.3,
            init={"shape": {"kind": "sphere", "radius": 5}, "velocity": [{"kind": "outward", "speed": 60}], "scale": 2},
            simulate=[{"module": "scale_size", "value": {"curve": "grow"}}],
        ),
        emitter(
            "wake",
            "main",
            spawn={"from": "hail", "at": "path", "rate": 23, "inherit_velocity": 0.1},
            life={"curve": "grow"},
            init={"color": [1, 0.5, 0.2]},
            simulate=[{"module": "drag", "value": 3}, {"module": "acceleration", "value": [0, 0, 60]}],
        ),
        emitter(
            "splat",
            "main",
            init={"position": [0, 0, 50]},
            simulate=[{"module": "acceleration", "value": [0, 0, -980]}, {"module": "collide", "die": True}],
        ),
        emitter(
            "stream",
            "main",
            spawn={"rate": 37, "delay": 0.1, "duration": 0.4},
            life=0.3,
            init={"position": {"curve": "sweep"}, "velocity": [upward(100)]},
        ),
        emitter("puddle", "main", spawn={"from": "splat", "at": "death", "count": 1}, life=0.5),
        emitter("mist", "main", spawn={"from": "stream", "at": "death", "count": 3}, init={"velocity": [aside]}),
    ]


def looks() -> list[dict[str, Any]]:
    """What the renderers read."""
    return [
        emitter(
            "sprite",
            "looks",
            init={"size": {"width": 40, "height": 60}, "rotation": 30, "color": {"parameter": "tint"}, "opacity": 0.8},
            simulate=[
                {"module": "spin", "value": 90},
                {"module": "scale_size", "value": {"curve": "grow"}},
                {"module": "scale_color", "value": {"curve": "colors"}},
                {"module": "scale_opacity", "value": {"curve": "steps"}},
            ],
        ),
        emitter(
            "streak",
            "looks",
            {"kind": "sprite", "material": "puff", "facing": "velocity", "stretch": 0.1},
            init={"size": 10, "velocity": [upward(100)]},
        ),
        emitter(
            "mesh",
            "looks",
            {"kind": "mesh", "mesh": "coal_bed", "material": "rock"},
            init={"scale": 1.5, "orientation": [20, 30, 40]},
            simulate=[{"module": "spin", "value": 120}, {"module": "scale_size", "value": {"curve": "grow"}}],
        ),
        emitter(
            "dart",
            "looks",
            {"kind": "mesh", "mesh": "coal_bed", "material": "rock", "facing": "velocity"},
            init={"orientation": [10, 0, 0], "velocity": [{"kind": "cone", "direction": [1, 2, 3], "speed": 100}]},
        ),
        emitter(
            "decal",
            "looks",
            {"kind": "decal", "material": "scorch", "depth": 20},
            init={"size": {"width": 160, "height": 260}, "rotation": 30, "color": [0.1, 0.2, 0.3]},
        ),
        emitter("ground", "looks", {"kind": "sprite", "material": "puff", "facing": "ground"}, init={"rotation": 30}),
        emitter(
            "light",
            "looks",
            {"kind": "light", "color": [1, 0.5, 0.2], "intensity": {"curve": "grow"}, "radius": 300},
            space="local",
            init={"color": [0.5, 1, 1]},
        ),
        emitter(
            "ribbon",
            "looks",
            {"kind": "ribbon", "material": "blade"},
            spawn={"rate": 30, "delay": 0.1, "duration": 0.5},
            life=0.4,
            init={"position": {"curve": "sweep"}, "size": 20},
            simulate=[{"module": "scale_size", "value": {"curve": "grow"}}],
        ),
    ]


def chances() -> list[dict[str, Any]]:
    """Chance: where and how fast particles start."""
    many: dict[str, Any] = {"spawn": {"count": MANY}, "life": {"random": [0.4, 0.8]}}
    cone = {"kind": "cone", "direction": [1, 0, 1], "angle": 35, "speed": {"random": [50, 100]}}
    outward = {"kind": "outward", "speed": 80}
    return [
        emitter(
            "ball_many",
            "chances",
            **many,
            init={
                "shape": {"kind": "sphere", "radius": 50, "inner_radius": 20, "arc": 250},
                "velocity": [outward],
                "size": {"random": [10, 30]},
            },
        ),
        emitter(
            "disc_many",
            "chances",
            **many,
            init={"shape": {"kind": "disc", "radius": 50, "inner_radius": 20}, "velocity": [cone]},
        ),
        emitter("box_many", "chances", **many, init={"shape": {"kind": "box", "size": [40, 80, 120]}}),
        emitter(
            "line_many",
            "chances",
            **many,
            init={
                "shape": {"kind": "line", "from": [-50, 0, 0], "to": [50, 20, 60]},
                "color": {"random": [[0, 0, 0], [1, 2, 3]]},
            },
        ),
        emitter("point_many", "chances", **many, init={"velocity": [outward]}),
        *(emitter(f"{shape['kind']}_many", "chances", **many, init={"shape": shape}) for shape in SHAPES),
        emitter(
            "lattice",
            "chances",
            spawn={"count": 60},
            life=0.8,
            init={"shape": {"kind": "grid", "count": [3, 5, 3], "size": [90, 100, 60]}, "velocity": [outward]},
        ),
        emitter(
            "few",
            "chances",
            {"kind": "mesh", "mesh": "coal_bed", "material": "rock"},
            spawn={"count": 30},
            life={"random": [0.4, 0.8]},
            init={
                "shape": {"kind": "sphere", "radius": 50},
                "velocity": [cone, outward],
                "scale": {"random": [1, 3]},
                "orientation": {"random": [[-180, -90, -180], [180, 90, 180]]},
                "color": {"random": [[0, 0, 0], [1, 2, 3]]},
            },
            simulate=[{"module": "drag", "value": {"random": [0, 4]}}],
        ),
    ]


SHAPES: list[dict[str, Any]] = [
    {"kind": "cylinder", "radius": 60, "inner_radius": 45, "height": 80, "arc": 200},
    {"kind": "cone", "angle": 40, "height": 90, "arc": 90},
    {"kind": "torus", "radius": 60, "tube_radius": 15, "arc": 300},
]


def swirls() -> list[dict[str, Any]]:
    """The noise, on a line much longer than its swirls. In the space of the effect: in that of the world its place
    would count, and our simulator has it in the middle."""
    line = {"shape": {"kind": "line", "from": [-900, -600, -300], "to": [900, 600, 300]}}
    noise = {"module": "curl_noise", "strength": 100, "scale": 0.02}
    return [
        emitter("noise_many", "swirls", space="local", spawn={"count": MANY * 2}, init=line, simulate=[noise]),
        emitter(
            "drift_many",
            "swirls",
            space="local",
            spawn={"count": MANY * 2},
            init={**line, "velocity": [upward(DRIFT)]},
            simulate=[{**noise, "scroll": [0, 0, DRIFT]}],
        ),
    ]


def effect() -> dict[str, Any]:
    base = variety.effect()
    return {
        **base,
        "duration": 1,
        "bounds": {"min": [-1500, -1500, -1500], "max": [1500, 1500, 1500]},
        "parameters": {
            "tint": {"type": "color", "default": [2, 0.5, 0.25]},
            "heat": {"type": "float", "default": 0.6, "min": 0, "max": 2},
        },
        "attachments": {"hand": {"position": [10, 20, 90]}},
        "curves": {
            **base["curves"],
            "grow": {"interpolation": "smooth", "keys": [[0, 0.5], [0.4, 2], [1, 1]]},
            "steps": {"interpolation": "step", "keys": [[0, 1], [0.3, 0.25], [1, 0.75]]},
            "colors": {"interpolation": "linear", "keys": [[0, 1, 0, 0.5], [0.5, 0, 1, 1], [1, 1, 1, 0]]},
            "rates": {"interpolation": "linear", "keys": [[0, 10], [1, 50]]},
            "limits": {"interpolation": "linear", "keys": [[0, 400], [1, 150]]},
        },
        "phases": [
            {"id": "main", "kind": "cast", "start": 0, "duration": 1},
            {"id": "late", "kind": "cast", "start": 0.3, "duration": 0.5},
            *(
                {"id": name, "kind": "impact", "start": {"event": name}, "duration": 1}
                for name in ("looks", "chances", "swirls")
            ),
        ],
        "emitters": moving() + looks() + chances() + swirls(),
    }


def born() -> dict[str, Any]:
    """On its own, because the time that Unreal takes to build a system grows with the square of its emitters."""
    whole = effect()
    return {**whole, "phases": whole["phases"][:1], "emitters": families()}


def surfaces() -> dict[str, Any]:
    """Born all over a mesh. Unreal throws its own dice for the place, so only where most of them are is compared."""
    whole = effect()
    born = {
        "shape": {"kind": "surface", "mesh": "coal_bed"},
        "position": [0, 0, 30],
        "velocity": [{"kind": "outward", "speed": 80}],
    }
    return {
        **whole,
        "phases": whole["phases"][:1],
        "emitters": [
            emitter("husk_many", "main", spawn={"count": 3000}, init=born),
            emitter("husk", "main", space="local", spawn={"count": 90}, init=born),
        ],
    }


def thinned() -> dict[str, Any]:
    """Of these only a part is born, as the game has set it."""
    whole, aside = effect(), {"kind": "cone", "direction": [1, 0, 1], "angle": 50, "speed": {"random": [40, 120]}}
    drops: dict[str, Any] = {"life": {"random": [0.3, 0.6]}, "init": {"velocity": [aside]}}
    return {
        **whole,
        "phases": whole["phases"][:1],
        "emitters": [
            emitter("sleet", "main", share=SOME, spawn={"count": 24}, **drops),
            emitter("slush", "main", spawn={"from": "sleet", "at": "death", "count": 2}, life=0.3),
            emitter("hoar", "main", spawn={"count": 6}, **drops),
            emitter("shred", "main", share=SOME, spawn={"from": "hoar", "at": "path", "rate": 29}, life=0.3),
            emitter("trickle", "main", share=OTHERS, spawn={"rate": 47}, life=0.3),
            emitter("nothing", "main", share=NONE, spawn={"rate": 47}, life=0.3),
        ],
    }


def loop() -> dict[str, Any]:
    """Half a second again and again: at the seam nothing may be missing or there twice."""
    return {
        **effect(),
        "duration": 0.5,
        "loop": True,
        "phases": [{"id": "main", "kind": "sustain", "start": 0, "duration": 0.5}],
        "emitters": [
            emitter("pulse", "main", life=0.5, simulate=[{"module": "scale_size", "value": {"curve": "grow"}}]),
            emitter("flow", "main", spawn={"rate": 41.3}, life=0.2, init={"position": {"curve": "sweep"}}),
            emitter("gust", "main", spawn={"rate": 40, "delay": 0.2, "duration": 0.3}, life=0.1),
            emitter("beat", "main", spawn={"count": 1, "delay": 0.1}, life=0.2),
            emitter("brink", "main", spawn={"count": 1, "delay": 0.49}, life=0.2),
            emitter("herd", "main", spawn={"count": {"random": [2, 9]}, "delay": 0.1}, life={"random": [0.2, 0.3]}),
            emitter("spray", "main", spawn={"rate": {"random": [20, 60]}}, life={"random": [0.2, 0.4]}),
            emitter(
                "gale",
                "main",
                space="local",
                spawn={"rate": 41.3},
                life=0.3,
                simulate=[{"module": "curl_noise", "strength": 900, "scale": 0.02, "scroll": [0, 300, 0]}],
            ),
            emitter("foam", "main", spawn={"from": "flow", "at": "death", "count": 2}, life=0.25),
            emitter(
                "comet",
                "main",
                spawn={"rate": 17, "delay": 0.1, "duration": 0.3},
                life={"random": [0.2, 0.4]},
                init={"position": {"curve": "sweep"}, "velocity": [upward(200)]},
            ),
            emitter("tail", "main", spawn={"from": "comet", "at": "path", "rate": 31}, life=0.2),
            emitter("flurry", "main", share=SOME, spawn={"rate": 53}, life=0.2),
        ],
    }


def seam() -> dict[str, Any]:
    """So long a loop that the rounding of its steps can be seen. What lives for a whole turn hands over to the next."""
    grow = [{"module": "scale_size", "value": {"curve": "grow"}}]
    return {
        **effect(),
        "duration": 8,
        "loop": True,
        "phases": [{"id": "main", "kind": "sustain", "start": 0, "duration": 8}],
        "emitters": [
            emitter("vigil", "main", life=8, simulate=grow),
            emitter("watch", "main", spawn={"count": 1, "delay": 3}, life=8, simulate=grow),
            emitter("pair", "main", life=16, simulate=grow),
        ],
    }


EFFECTS = {
    "conformance": effect,
    "conformance-born": born,
    "conformance-share": thinned,
    "conformance-surface": surfaces,
    "conformance-loop": loop,
    "conformance-seam": seam,
}


def write(folder: Path, name: str = "conformance") -> Path:
    variety.write(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    manifest.update(id=f"attacks/{name}", name=name)
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (folder / "effect.json").write_text(json.dumps(EFFECTS[name]()), encoding="utf-8")
    return folder


if __name__ == "__main__":
    for effect_name in EFFECTS:
        write(Path(sys.argv[1]) / effect_name, effect_name)
