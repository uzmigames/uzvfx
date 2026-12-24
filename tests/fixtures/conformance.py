"""Two effects to compare an engine with our simulator: each emitter has one thing to show.

    python -m tests.fixtures.conformance <folder>

They are made from the files of the variety. In the first one the timed phases and each event become a system of their
own; the second one is a loop. Emitters whose name ends in _many have so many particles that the GPU simulates them.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from tests.fixtures import variety

MANY = 400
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
                "shape": {"kind": "sphere", "radius": 50, "inner_radius": 20},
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


def swirls() -> list[dict[str, Any]]:
    """The noise: particles at rest on a line much longer than its swirls, and others that move with it. Those stay in
    their swirl and are pushed the same way all the time; if the noise went another way, they would hardly be moved."""
    line = {"shape": {"kind": "line", "from": [-900, -600, -300], "to": [900, 600, 300]}}
    noise = {"module": "curl_noise", "strength": 100, "scale": 0.02}
    return [
        emitter("noise_many", "swirls", spawn={"count": MANY * 2}, init=line, simulate=[noise]),
        emitter(
            "drift_many",
            "swirls",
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
        "parameters": {"tint": {"type": "color", "default": [2, 0.5, 0.25]}},
        "attachments": {"hand": {"position": [10, 20, 90]}},
        "curves": {
            **base["curves"],
            "grow": {"interpolation": "smooth", "keys": [[0, 0.5], [0.4, 2], [1, 1]]},
            "steps": {"interpolation": "step", "keys": [[0, 1], [0.3, 0.25], [1, 0.75]]},
            "colors": {"interpolation": "linear", "keys": [[0, 1, 0, 0.5], [0.5, 0, 1, 1], [1, 1, 1, 0]]},
            "rates": {"interpolation": "linear", "keys": [[0, 10], [1, 50]]},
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
        ],
    }


EFFECTS = {"conformance": effect, "conformance-loop": loop}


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
