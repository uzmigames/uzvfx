"""Black smoke of something that burns: a simulated foot with fire in it, and clouds that lean with the wind."""

from library.kit import (
    STAY,
    Sample,
    book_material,
    chance,
    cone,
    curve,
    do,
    emitter,
    glow,
    linear,
    noise,
    smooth,
    sprite,
)

UP = [0, 0, 1]

SAMPLE = Sample(
    "Smoke column",
    "Biomes",
    ["smoke", "fire", "loop"],
    {
        "duration": 6,
        "loop": True,
        "seed": 61,
        "bounds": {"min": [-1150, -1150, -1150], "max": [1150, 1150, 2010]},
        "curves": {
            "stay": STAY,
            "open": smooth([0, 0.6], [0.4, 1.2], [1, 2.4]),
            "thin": smooth([0, 0], [0.18, 0.75], [0.5, 0.55], [1, 0]),
            "cooling": smooth([0, 1, 1, 1], [0.5, 1, 0.45, 0.2], [1, 0.3, 0.05, 0.02]),
            "flicker": linear([0, 20], [0.12, 26], [0.27, 17], [0.41, 24], [0.58, 18], [0.73, 27], [0.88, 21], [1, 20]),
        },
        "phases": [{"id": "burn", "kind": "sustain", "start": 0, "duration": 6}],
        "emitters": [
            emitter(
                "clouds",
                "burn",
                {"rate": 9},
                chance(3.4, 4.8),
                sprite("cloud", sort="age"),
                {
                    "shape": {"kind": "disc", "radius": 90},
                    "position": [0, 0, 330],
                    "velocity": [cone(UP, 9, chance(190, 260))],
                    "size": chance(330, 460),
                    "rotation": chance(-180, 180),
                    "color": [0.27, 0.25, 0.235],
                },
                [
                    do("acceleration", [30, 11, 4]),
                    noise(66, 0.0035, [0, 0, -70]),
                    do("drag", 0.22),
                    do("spin", chance(-14, 14)),
                    do("scale_size", curve("open")),
                ],
            ),
            emitter(
                "column",
                "burn",
                {"rate": 0.5},
                4,
                sprite("column", pivot=[0.5, 0.02], sort="none"),
                {"size": 1000, "start_frame": chance(0, 16), "color": [0.27, 0.245, 0.23]},
                [do("scale_opacity", curve("stay"))],
                importance="important",
            ),
            emitter(
                "embers",
                "burn",
                {"rate": 16},
                chance(1.4, 2.6),
                sprite("ember", facing="velocity", stretch=0.02, sort="none"),
                {
                    "shape": {"kind": "disc", "radius": 45},
                    "position": [0, 0, 40],
                    "velocity": [cone(UP, 14, chance(200, 420))],
                    "size": chance(1.6, 3.8),
                    "color": [14, 4.6, 0.9],
                },
                [noise(240, 0.008, [0, 0, -70]), do("drag", 0.5), do("scale_color", curve("cooling"))],
            ),
            emitter(
                "light",
                "burn",
                {"count": 1},
                6,
                {
                    "kind": "light",
                    "color": [1, 0.38, 0.1],
                    "intensity": curve("flicker"),
                    "radius": 1100,
                    "on_smoke": False,
                },
                {"position": [0, 0, 60]},
                importance="important",
            ),
        ],
        "materials": {
            "column": book_material("column", 2.6, fire=12, soft=60),
            "cloud": book_material("puff", curve("thin"), pace=0.8, soft=80),
            "ember": glow(1.3, 4),
        },
        "tiers": {"low": {"spawn_scale": 0.55, "disable": ["embers"]}, "medium": {"spawn_scale": 0.8}},
    },
)
