"""Black smoke of something that burns out of sight: a dense foot, a column that opens and leans with the wind."""

from library.kit import Sample, chance, cone, curve, do, emitter, glow, noise, smoke_material, smooth, sprite

SAMPLE = Sample(
    "Smoke column",
    "Biomes",
    ["smoke", "fire", "loop"],
    {
        "duration": 6,
        "loop": True,
        "seed": 61,
        "bounds": {"min": [-330, -520, -190], "max": [600, 550, 1540]},
        "curves": {
            "open": smooth([0, 0.4], [0.4, 1], [1, 2.1]),
            "show": smooth([0, 0], [0.08, 0.95], [0.5, 0.7], [1, 0]),
            "wear": smooth([0, 0.1], [0.45, 0.22], [1, 0.85]),
            "cooling": smooth([0, 1, 1, 1], [0.5, 1, 0.45, 0.2], [1, 0.3, 0.05, 0.02]),
        },
        "phases": [{"id": "burn", "kind": "sustain", "start": 0, "duration": 6}],
        "emitters": [
            emitter(
                "column",
                "burn",
                {"rate": 13},
                chance(3.8, 5.4),
                sprite("smoke", sort="age"),
                {
                    "shape": {"kind": "disc", "radius": 34},
                    "position": [0, 0, 20],
                    "velocity": [cone([0, 0, 1], 9, chance(170, 250))],
                    "size": chance(120, 175),
                    "rotation": chance(-180, 180),
                    "color": [0.07, 0.064, 0.06],
                },
                [
                    do("acceleration", [26, 9, 14]),
                    noise(66, 0.0045, [0, 0, -70]),
                    do("drag", 0.22),
                    do("spin", chance(-22, 22)),
                    do("scale_size", curve("open")),
                ],
            ),
            emitter(
                "embers",
                "burn",
                {"rate": 12},
                chance(1.4, 2.6),
                sprite("ember", facing="velocity", stretch=0.02, sort="none"),
                {
                    "shape": {"kind": "disc", "radius": 30},
                    "position": [0, 0, 20],
                    "velocity": [cone([0, 0, 1], 14, chance(180, 330))],
                    "size": chance(1.6, 3.6),
                    "color": [14, 4.6, 0.9],
                },
                [noise(200, 0.01, [0, 0, -70]), do("drag", 0.5), do("scale_color", curve("cooling"))],
            ),
        ],
        "materials": {
            "smoke": smoke_material(curve("wear"), curve("show"), tile=0.6, speed=[0.01, 0.05], softness=0.4, soft=40),
            "ember": glow(1.3, 4),
        },
        "tiers": {"low": {"spawn_scale": 0.55, "disable": ["embers"]}, "medium": {"spawn_scale": 0.8}},
    },
)
