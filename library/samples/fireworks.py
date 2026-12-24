"""Rockets that climb with a trail and burst high above into falling stars, each with a colour of its own."""

from library.kit import Sample, born, chance, cone, curve, do, emitter, glow, outward, smoke_material, smooth, sprite

UP = [0, 0, 1]
GRAVITY = do("acceleration", [0, 0, -980])

SAMPLE = Sample(
    "Fireworks",
    "Biomes",
    ["fire", "festival", "burst"],
    {
        "duration": 3.2,
        "loop": False,
        "seed": 97,
        "bounds": {"min": [-440, -680, -40], "max": [540, 560, 1570]},
        "curves": {
            "fade": smooth([0, 1], [0.55, 0.85], [1, 0]),
            "shrink": smooth([0, 1], [0.6, 0.8], [1, 0.25]),
            "snap": smooth([0, 1], [0.3, 0.6], [1, 0]),
            "wear": smooth([0, 0.2], [1, 0.8]),
            "veil": smooth([0, 0], [0.15, 0.28], [1, 0]),
        },
        "phases": [{"id": "show", "kind": "impact", "start": 0, "duration": 3.2}],
        "emitters": [
            emitter(
                "haze",
                "show",
                born("rockets", "death", 7, 0.1),
                chance(1.1, 1.8),
                sprite("haze"),
                {
                    "shape": {"kind": "sphere", "radius": 70},
                    "velocity": [outward(chance(60, 170))],
                    "size": chance(190, 320),
                    "rotation": chance(-180, 180),
                    "color": [0.2, 0.19, 0.2],
                },
                [do("drag", 1.6)],
            ),
            emitter(
                "rockets",
                "show",
                {"rate": 2.4, "duration": 2.1},
                chance(0.85, 1.05),
                sprite("spark", facing="velocity", stretch=0.012, sort="none"),
                {
                    "shape": {"kind": "disc", "radius": 260},
                    "velocity": [cone(UP, 7, chance(1500, 1750))],
                    "size": 9,
                    "color": {"random": [[0.4, 0.2, 0.15], [7, 3.2, 8]]},
                },
                [GRAVITY],
                importance="important",
            ),
            emitter(
                "trail",
                "show",
                born("rockets", "path", 90, 0.06),
                chance(0.25, 0.6),
                sprite("spark", facing="velocity", stretch=0.02, sort="none"),
                {"velocity": [cone([0, 0, -1], 35, chance(30, 130))], "size": chance(2.5, 5), "color": [14, 6.5, 2]},
                [do("scale_opacity", curve("fade")), do("scale_size", curve("shrink"))],
            ),
            emitter(
                "stars",
                "show",
                born("rockets", "death", 70, 0.25, color=True),
                chance(0.9, 1.5),
                sprite("spark", facing="velocity", stretch=0.045, sort="none"),
                {"velocity": [outward(chance(520, 640))], "size": chance(7, 11), "color": [1.5, 1.5, 1.5]},
                [
                    do("acceleration", [0, 0, -260]),
                    do("drag", 1.7),
                    do("scale_opacity", curve("fade")),
                    do("scale_size", curve("shrink")),
                ],
                importance="important",
            ),
            emitter(
                "glitter",
                "show",
                born("rockets", "death", 40, 0.25),
                chance(1, 1.7),
                sprite("spark", sort="none"),
                {"velocity": [outward(chance(120, 520))], "size": chance(3, 5), "color": [15, 11, 6]},
                [do("acceleration", [0, 0, -200]), do("drag", 1.9), do("scale_opacity", curve("fade"))],
            ),
            emitter(
                "flash",
                "show",
                born("rockets", "death", 1, color=True),
                0.16,
                [
                    sprite("flash", sort="none"),
                    {"kind": "light", "color": [1, 0.9, 0.8], "intensity": curve("snap"), "radius": 2200},
                ],
                {"size": 430, "color": [1, 1, 1]},
                [do("scale_opacity", curve("snap"))],
                importance="important",
            ),
        ],
        "materials": {
            "spark": glow(1.1, 4),
            "flash": glow(3, 40),
            "haze": smoke_material(curve("wear"), curve("veil"), tile=0.5, soft=30),
        },
        "tiers": {"low": {"spawn_scale": 0.5, "disable": ["haze", "glitter"]}, "medium": {"spawn_scale": 0.8}},
    },
    importance="important",
)
