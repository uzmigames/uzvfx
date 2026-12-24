"""Writes the sources of the simulated smoke and fire, library/textures/<name>.json, each with its many small jets.

    python -B -m library.simulations

What the numbers mean: schemas/texture.schema.json. How to choose them: docs/analysis/uzvfx-foundation, F-045.
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path
from typing import Any

Json = dict[str, Any]
Range = tuple[float, float]


def jet(way: tuple[float, float, float], at: tuple[float, float, float], radius: float, speed: float) -> Json:
    push = [round(speed * part, 2) for part in way]
    return {"at": [round(part, 3) for part in at], "radius": round(radius, 3), "push": push}


def around(count: int, seed: int, high: float, speed: float, up: float, radius: Range, off: float) -> list[Json]:
    """Jets in a ring, outwards and as much as `up` upwards."""
    dice, made = random.Random(seed), []
    for i in range(count):
        angle = 2 * math.pi * (i + dice.uniform(-0.35, 0.35)) / count
        fast, rise = dice.uniform(0.5, 1.25), dice.uniform(0.1, 1.4) * up
        x, y = math.cos(angle), math.sin(angle)
        made.append(jet((x, y, rise), (x * off, y * off, high + off * 0.6 * rise), dice.uniform(*radius), speed * fast))
    return made


def ball(count: int, seed: int, high: float, speed: float, radius: Range, off: float) -> list[Json]:
    """Jets in all directions."""
    dice, made = random.Random(seed), []
    for i in range(count):
        z = 1 - 2 * (i + 0.5) / count
        angle, side = i * 2.39996 + dice.uniform(-0.4, 0.4), math.sqrt(1 - z * z)
        fast = dice.uniform(0.5, 1.25)
        x, y = side * math.cos(angle), side * math.sin(angle)
        made.append(jet((x, y, z), (x * off, y * off, high + off * z), dice.uniform(*radius), speed * fast))
    return made


def falling(count: int, seed: int, half: float, high: float, radius: Range, speed: float) -> list[Json]:
    """Jets side by side, downwards."""
    dice = random.Random(seed)
    places = [half * (2 * (i + dice.uniform(0.1, 0.9)) / count - 1) for i in range(count)]
    return [jet((0, 0, -1), (x, 0, high), dice.uniform(*radius), speed * dice.uniform(0.7, 1.2)) for x in places]


def turning(count: int, low: float, high: float, spin: float, up: float, uneven: float) -> list[Json]:
    """Rings one over the other, wider above, that keep the air turning."""
    made = []
    for i in range(count):
        ring = round(low + (high - low) * (i / count) ** 1.3, 3)
        place = {"at": [0, 0, round(0.04 + 0.9 * i / count, 3)], "ring": ring, "radius": 0.03}
        made.append({**place, "spin": spin, "push": [0, 0, up], "lumps": 14, "uneven": uneven})
    return made


def spurting(count: int, seed: int, wide: float) -> list[Json]:
    """Thin jets from one point, upwards, each up to `wide` to the side: the straightest go the farthest."""
    dice, made = random.Random(seed), []
    for _ in range(count):
        angle, aside = dice.uniform(0, 2 * math.pi), wide * dice.random()
        way = (aside * math.cos(angle), aside * math.sin(angle), 1.0)
        one = jet(way, (way[0] * 0.03, way[1] * 0.03, 0.05), dice.uniform(0.005, 0.01), dice.uniform(0.7, 1.15))
        made.append({**one, "smoke": 14, "uneven": 0.32, "lumps": 52, "to": round(dice.uniform(0.02, 0.05), 3)})
    return made


def each(jets: list[Json], **more: float) -> list[Json]:
    return [{**one, **more} for one in jets]


BURST: Json = {
    "seconds": 1.2,
    "begin": 0.03,
    "pace": 1.7,
    "cells": 192,
    "swirl": 0.45,
    "drag": 3,
    "fade": 0.5,
    "turbulence": {"strength": 14, "size": 0.06, "speed": 1},
    "fire": {"rate": 5, "heat": 1.3, "smoke": 0.8, "expansion": 0.7, "ignition": 0.05},
    "look": {"thickness": 40, "glow": 7, "shade": 0.7, "scatter": 0.5},
}
HOT: Json = {"to": 0.05, "fuel": 1.5, "heat": 1.3, "smoke": 0.06, "uneven": 0.8, "lumps": 22}
CORE: Json = {"radius": 0.06, **HOT, "uneven": 1.2, "lumps": 14}
COLD: Json = {"to": 0.05, "heat": 0.4, "smoke": 1, "uneven": 0.8, "lumps": 22}
EMBER: Json = {"fuel": 1, "heat": 0.7, "smoke": 0.12, "uneven": 0.9, "lumps": 24}
FINE, WIDE = (0.02, 0.038), (0.022, 0.042)

SIMULATIONS: dict[str, Json] = {
    # A blast on the ground, from the side.
    "blast": {
        **BURST,
        "floor": 0.06,
        "seed": 6,
        "lift": 1.4,
        "cooling": 0.9,
        "sources": [
            {"at": [0, 0, 0.11], **CORE, "outward": 50},
            *each(around(22, 6, 0.1, 9, 0.7, FINE, 0.07), **HOT),
            *each(around(11, 7, 0.13, 7.2, 2.2, FINE, 0.04), **HOT),
        ],
    },
    # A ball of fire in the air.
    "fireball": {
        **BURST,
        "seed": 9,
        "lift": 1,
        "cooling": 1.1,
        "sources": [
            {"at": [0, 0, 0.48], **CORE, "outward": 45},
            *each(ball(30, 3, 0.48, 6, (0.02, 0.036), 0.06), **HOT),
        ],
    },
    # Smoke or dust that opens and thins out.
    "puff": {
        **{key: value for key, value in BURST.items() if key != "fire"},
        "seconds": 2,
        "fade": 0.8,
        "seed": 12,
        "lift": 0.4,
        "cooling": 8,
        "sources": [
            {"at": [0, 0, 0.48], "radius": 0.09, **COLD, "lumps": 12, "outward": 34},
            *each(ball(26, 6, 0.48, 5, WIDE, 0.06), **COLD),
        ],
    },
    # A fire that burns on, without a seam.
    "campfire": {
        "seconds": 1.8,
        "begin": 1,
        "overlap": 0.5,
        "cells": 192,
        "depth": 0.75,
        "floor": 0.03,
        "seed": 5,
        "lift": 9,
        "swirl": 0.25,
        "drag": 1.2,
        "cooling": 2.6,
        "fade": 3,
        "turbulence": {"strength": 6, "size": 0.07, "speed": 2},
        "fire": {"rate": 3.5, "heat": 1.7, "smoke": 0.2, "expansion": 0.3, "ignition": 0.05},
        "look": {"thickness": 10, "glow": 6, "shade": 0.6, "scatter": 0.5},
        "sources": [
            {
                "at": [0, 0, 0.04],
                "radius": 0.16,
                "flat": 0.25,
                "fuel": 0.7,
                "heat": 0.5,
                "smoke": 0.1,
                "uneven": 0.9,
                "lumps": 8,
            }
        ],
    },
    # Something thick that spurts from a point, upwards in the picture: strands that part into drops. It hardly falls,
    # because the picture is turned to where it flies.
    "spurt": {
        "seconds": 0.8,
        "begin": 0.03,
        "pace": 1.4,
        "cells": 256,
        "depth": 0.6,
        "seed": 11,
        "lift": -0.5,
        "drag": 0,
        "fade": 1.6,
        "drops": {"count": 9000, "size": 0.005, "stretch": 1, "spray": 0.03},
        "look": {"thickness": 300, "glow": 0, "shade": 0.35, "scatter": 0.3},
        "sources": spurting(20, 5, 0.5),
    },
    # Water that is hit: a crown of spikes, white with foam, which falls back.
    "splash": {
        "seconds": 1,
        "begin": 0.04,
        "pace": 1.3,
        "cells": 256,
        "depth": 0.7,
        "floor": 0.04,
        "seed": 4,
        "lift": -3.3,
        "drag": 0.7,
        "fade": 1.3,
        "drops": {"count": 80000, "size": 0.008, "stretch": 0.85, "spray": 0.1},
        "look": {"thickness": 260, "glow": 0, "shade": 0.3, "scatter": 0.35},
        "sources": [
            # The jet in its middle, the crown, and what flies low.
            {
                "at": [0, 0, 0.05],
                "ring": 0.04,
                "radius": 0.02,
                "push": [0.15, 0, 1.15],
                "smoke": 12,
                "uneven": 0.8,
                "lumps": 34,
                "to": 0.05,
            },
            {
                "at": [0, 0, 0.05],
                "ring": 0.07,
                "radius": 0.02,
                "push": [0.36, 0, 0.85],
                "smoke": 11,
                "uneven": 0.9,
                "lumps": 28,
                "to": 0.05,
            },
            {
                "at": [0, 0, 0.05],
                "ring": 0.09,
                "radius": 0.016,
                "push": [0.55, 0, 0.42],
                "smoke": 9,
                "uneven": 0.8,
                "lumps": 24,
                "to": 0.04,
            },
        ],
    },
    # Water that runs sideways and tears, without a seam, with its head at the right: what follows a blade.
    "stream": {
        "columns": 4,
        "rows": 4,
        "seconds": 0.5,
        "begin": 0.9,
        "overlap": 0.12,
        "cells": 256,
        "depth": 0.4,
        "seed": 21,
        "lift": 0,
        "drag": 1.2,
        "fade": 1.2,
        "drops": {"count": 80000, "size": 0.008, "stretch": 0.35, "spray": 0.05},
        "look": {"thickness": 200, "glow": 0, "shade": 0.3, "scatter": 0.35},
        "sources": [
            {
                "at": [0.44, 0, z],
                "radius": 0.05,
                "push": [-1.9, 0, way],
                "to": 1.6,
                "smoke": full,
                "uneven": 0.6,
                "lumps": 13,
            }
            for z, way, full in ((0.42, -0.12, 9), (0.5, 0, 12), (0.58, 0.12, 9), (0.34, -0.2, 3), (0.66, 0.2, 3))
        ],
    },
    # Water that a blow drives over the ground, from above: a wall that thins out, tears into fingers and stops.
    "surge": {
        "view": "top",
        "seconds": 1.1,
        "begin": 0.03,
        "pace": 1.7,
        "cells": 256,
        "depth": 0.25,
        "seed": 8,
        "lift": 0,
        "drag": 5,
        "fade": 2,
        "drops": {"count": 60000, "size": 0.011, "stretch": 0.25, "spray": 0.03},
        "look": {"thickness": 200, "glow": 0, "shade": 0.3, "scatter": 0.3},
        "sources": [
            {
                "at": [0, 0, 0.1],
                "ring": ring,
                "radius": 0.02,
                "push": [speed, 0, 0],
                "smoke": full,
                "uneven": 0.8,
                "lumps": lumps,
                "to": 0.04,
            }
            for ring, speed, full, lumps in ((0.06, 0.5, 4, 44), (0.08, 0.66, 4, 38), (0.1, 0.8, 3, 30))
        ],
    },
    # Fire that is torn away sideways, without a seam: what burns and flies, with its head at the right.
    "comet": {
        "columns": 4,
        "rows": 4,
        "seconds": 0.5,
        "begin": 1,
        "overlap": 0.25,
        "steps": 420,
        "cells": 208,
        "depth": 0.5,
        "seed": 14,
        "lift": 0,
        "swirl": 0.45,
        "drag": 0.4,
        "cooling": 6.5,
        "fade": 3,
        "turbulence": {"strength": 22, "size": 0.06, "speed": 3},
        "fire": {"rate": 6, "heat": 1.8, "smoke": 0.5, "expansion": 0.12, "ignition": 0.05},
        "look": {"thickness": 22, "glow": 7, "shade": 0.7, "scatter": 0.5},
        "sources": [
            {"at": [0.38, 0, 0.5], "radius": 0.07, "push": [-4.5, 0, 0], **EMBER, "uneven": 0.7, "lumps": 12},
            *each(
                [jet((-1, 0, 0), (0.36 - 0.015 * abs(i), 0, 0.5 + 0.03 * i), 0.024, 5) for i in (-3, -1, 2, 4)],
                **EMBER,
            ),
            # The wind of its flight.
            *(
                {"at": [x, y, z], "radius": 0.1, "push": [-3.6, 0, 0], "uneven": 1.2, "lumps": 14}
                for x in (0.22, 0.04, -0.14, -0.32, -0.46)
                for y in (-0.08, 0.08)
                for z in (0.32, 0.5, 0.68)
            ),
        ],
    },
    # Thick smoke over a fire, without a seam.
    "column": {
        "columns": 4,
        "rows": 4,
        "seconds": 1.6,
        "begin": 1.6,
        "overlap": 0.6,
        "cells": 176,
        "depth": 0.75,
        "floor": 0.02,
        "seed": 5,
        "lift": 9,
        "swirl": 0.4,
        "drag": 1.4,
        "cooling": 1,
        "fade": 1.3,
        "turbulence": {"strength": 7, "size": 0.06, "speed": 2},
        "fire": {"rate": 3, "heat": 1.6, "smoke": 0.9, "expansion": 0.15, "ignition": 0.05},
        "look": {"thickness": 60, "glow": 12, "shade": 0.7, "scatter": 0.5},
        "sources": [
            {
                "at": [0, 0, 0.035],
                "radius": 0.05,
                "flat": 0.4,
                "fuel": 0.7,
                "heat": 0.7,
                "smoke": 0.35,
                "uneven": 0.9,
                "lumps": 18,
            }
        ],
    },
    # Dust that turns and rises, without a seam.
    "whirl": {
        "columns": 4,
        "rows": 4,
        "seconds": 2.4,
        "begin": 2.5,
        "overlap": 0.8,
        "cells": 176,
        "depth": 0.75,
        "floor": 0.02,
        "seed": 5,
        "lift": 0,
        "swirl": 0.08,
        "drag": 0.2,
        "cooling": 5,
        "fade": 0.7,
        "turbulence": {"strength": 1.5, "size": 0.08, "speed": 2},
        "look": {"thickness": 30, "shade": 0.7, "scatter": 0.5},
        "sources": [
            *turning(12, 0.05, 0.17, 5, 0.55, 0.3),
            {"at": [0, 0, 0.04], "ring": 0.07, "radius": 0.04, "smoke": 0.8, "uneven": 0.9, "lumps": 16},
        ],
    },
    # Fog that lies on the ground and turns slowly, without a seam.
    "fog": {
        "columns": 4,
        "rows": 4,
        "seconds": 5,
        "begin": 5,
        "overlap": 2,
        "cells": 160,
        "depth": 0.5,
        "floor": 0.2,
        "seed": 8,
        "lift": 0,
        "weight": 0.2,
        "swirl": 0.25,
        "drag": 0.8,
        "fade": 0.55,
        "turbulence": {"strength": 0.9, "size": 0.13, "speed": 0.5},
        "look": {"thickness": 14, "shade": 0.8, "scatter": 0.6},
        "sources": [
            {"at": [x, y, 0.25], "radius": 0.075, "flat": 0.5, "smoke": 0.55, "uneven": 1.6, "lumps": 7}
            for x, y in ((-0.17, 0.03), (-0.08, -0.05), (0.02, 0.05), (0.1, -0.02), (0.18, 0.03))
        ],
    },
    # Water that falls over an edge and breaks into mist, without a seam. Heavy gas alone opens like a mushroom, so jets
    # all the way down keep it falling.
    "waterfall": {
        "columns": 4,
        "rows": 4,
        "seconds": 0.8,
        "begin": 1.8,
        "overlap": 0.4,
        "steps": 270,
        "cells": 192,
        "depth": 0.375,
        "floor": 0.08,
        "seed": 3,
        "lift": 0,
        "weight": 2,
        "swirl": 0.25,
        "drag": 0.6,
        "fade": 1.1,
        "turbulence": {"strength": 5, "size": 0.05, "speed": 3},
        "look": {"thickness": 34, "shade": 0.6, "scatter": 0.6},
        "sources": [
            *each(falling(11, 3, 0.2, 0.97, (0.016, 0.026), 2.1), smoke=1.6, uneven=1.8, lumps=30),
            *(
                {"at": [x, 0, z], "radius": 0.06, "push": [0, 0, -2.1], "uneven": 1.2, "lumps": 16}
                for z in (0.84, 0.7, 0.56, 0.42)
                for x in (-0.18, -0.09, 0, 0.09, 0.18)
            ),
        ],
    },
    # Water that is pushed up and falls back around, without a seam.
    "fountain": {
        "columns": 4,
        "rows": 4,
        "seconds": 0.9,
        "begin": 2.4,
        "steps": 360,
        "overlap": 0.4,
        "cells": 192,
        "depth": 0.75,
        "floor": 0.05,
        "seed": 4,
        "lift": 0,
        "weight": 8,
        "swirl": 0.2,
        "drag": 0.4,
        "fade": 0.9,
        "turbulence": {"strength": 6, "size": 0.05, "speed": 2},
        "look": {"thickness": 40, "shade": 0.6, "scatter": 0.6},
        "sources": [{"at": [0, 0, 0.08], "radius": 0.024, "push": [0, 0, 9], "smoke": 1.6, "uneven": 1, "lumps": 30}],
    },
    # Dust that a blow drives over the ground, from above.
    "shock": {
        "view": "top",
        "seconds": 0.9,
        "begin": 0.03,
        "pace": 1.6,
        "cells": 224,
        "depth": 0.25,
        "floor": 0.02,
        "seed": 7,
        "lift": 0.3,
        "weight": 0.5,
        "swirl": 0.35,
        "drag": 2.8,
        "cooling": 9,
        "fade": 1.6,
        "turbulence": {"strength": 5, "size": 0.06, "speed": 1},
        "look": {"thickness": 70, "glow": 30, "shade": 0.7, "scatter": 0.5},
        "sources": [
            {"at": [0, 0, 0.04], "ring": 0.12, "radius": 0.03, "to": 0.05, "smoke": 0.8, "uneven": 1, "lumps": 16},
            *each(around(40, 5, 0.045, 8, 0.03, (0.014, 0.026), 0.12), to=0.06, smoke=1, uneven=0.7, lumps=26),
        ],
    },
}


def text(simulation: Json) -> str:
    """The file: one line for each value and each source."""
    lines = [f'    "{key}": {json.dumps(value)}' for key, value in simulation.items() if key != "sources"]
    sources = ",\n".join("      " + json.dumps(source) for source in simulation["sources"])
    lines.append(f'    "sources": [\n{sources}\n    ]')
    return '{\n  "size": [2048, 2048],\n  "simulation": {\n' + ",\n".join(lines) + "\n  }\n}\n"


if __name__ == "__main__":
    for name, simulation in SIMULATIONS.items():
        file = Path(__file__).resolve().parent / "textures" / f"{name}.json"
        file.write_text(text(simulation), encoding="utf-8", newline="\n")
