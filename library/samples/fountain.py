"""A jet of water that rises, falls back, bounces once in small drops and wets the air around it."""

from library.kit import (
    Sample,
    born,
    chance,
    cone,
    curve,
    do,
    drop_material,
    emitter,
    floor,
    smoke_material,
    smooth,
    sprite,
    use,
)

UP = [0, 0, 1]
GRAVITY = do("acceleration", [0, 0, -980])
WATER = [0.62, 0.72, 0.82]

SAMPLE = Sample(
    "Fountain",
    "Biomes",
    ["water", "loop"],
    {
        "duration": 4,
        "loop": True,
        "seed": 107,
        "bounds": {"min": [-360, -370, -200], "max": [370, 330, 400]},
        "curves": {
            "leave": smooth([0, 1], [0.3, 0.7], [1, 0]),
            "open": smooth([0, 0.15], [0.35, 0.7], [1, 1]),
            "mist": smooth([0, 0], [0.3, 0.3], [0.7, 0.22], [1, 0]),
            "spread": smooth([0, 0.5], [1, 1.6]),
        },
        "phases": [{"id": "run", "kind": "sustain", "start": 0, "duration": 4}],
        "emitters": [
            emitter(
                "rings",
                "run",
                born("jet", "death", 1),
                chance(0.25, 0.45),
                sprite("ring", facing="ground", sort="none"),
                {"position": [0, 0, 0.8], "size": chance(10, 26), "color": WATER, "opacity": chance(0.2, 0.55)},
                [do("scale_size", curve("open"))],
            ),
            emitter(
                "mist",
                "run",
                {"rate": 12},
                chance(1.1, 1.9),
                sprite("mist"),
                {
                    "shape": {"kind": "disc", "radius": 90},
                    "position": [0, 0, 30],
                    "velocity": [cone(UP, 50, chance(20, 60))],
                    "size": chance(110, 190),
                    "rotation": chance(-180, 180),
                    "color": [0.7, 0.76, 0.84],
                },
                [do("scale_size", curve("spread"))],
            ),
            emitter(
                "jet",
                "run",
                {"rate": 210},
                3,
                sprite("drop", facing="velocity", stretch=0.03, sort="none"),
                {
                    "position": [0, 0, 40],
                    "velocity": [cone(UP, 11, chance(660, 770))],
                    "size": {"width": chance(2.4, 4.6), "height": 5},
                    "color": WATER,
                    "opacity": chance(0.5, 0.95),
                },
                [GRAVITY, {**floor(), "die": True}],
                importance="important",
            ),
            emitter(
                "spray",
                "run",
                born("jet", "path", 1.6, 0.8),
                chance(0.3, 0.6),
                sprite("drop", facing="velocity", stretch=0.025, sort="none"),
                {
                    "velocity": [cone(UP, 180, chance(10, 60))],
                    "size": {"width": chance(1.2, 2), "height": 2},
                    "color": WATER,
                    "opacity": chance(0.3, 0.7),
                },
                [GRAVITY, {**floor(), "die": True}],
            ),
            emitter(
                "crowns",
                "run",
                born("jet", "death", 3),
                chance(0.2, 0.4),
                sprite("drop", facing="velocity", stretch=0.025, sort="none"),
                {
                    "position": [0, 0, 1],
                    "velocity": [cone(UP, 48, chance(70, 210))],
                    "size": {"width": chance(1, 2), "height": 2},
                    "color": WATER,
                    "opacity": chance(0.4, 0.9),
                },
                [GRAVITY, {**floor(), "die": True}],
            ),
        ],
        "materials": {
            "drop": drop_material(),
            "ring": {
                "blend": "alpha",
                "layers": [
                    use("mask", map={"texture": "rings", "channel": "mask"}, bend=0),
                    use("opacity", value=curve("leave")),
                ],
            },
            "mist": smoke_material(0.2, curve("mist"), tile=0.4, soft=40, softness=0.8),
        },
        "tiers": {"low": {"spawn_scale": 0.4, "disable": ["spray", "crowns"]}, "medium": {"spawn_scale": 0.7}},
    },
)
