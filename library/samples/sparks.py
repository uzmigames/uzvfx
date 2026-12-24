"""A blade that hits stone or steel: a flash of two frames, a fan of sparks to one side, a few slow ones, a wisp."""

from library.kit import (
    Json,
    Sample,
    chance,
    cone,
    curve,
    do,
    emitter,
    floor,
    glow,
    linear,
    smoke_material,
    smooth,
    sprite,
)

GRAVITY = do("acceleration", [0, 0, -980])


LAMP = {"kind": "light", "color": [1, 0.6, 0.25], "intensity": curve("lamp"), "radius": 330}
Pair = tuple[float, float]


def spark(name: str, count: Pair, life: Pair, angle: float, speed: Pair, size: Pair) -> Json:
    return emitter(
        name,
        "hit",
        {"count": chance(*count)},
        chance(*life),
        sprite("spark", facing="velocity", stretch=0.032, sort="none"),
        {
            "position": [0, 0, 110],
            "velocity": [cone([1, 0.25, 0.55], angle, chance(*speed))],
            "size": chance(*size),
            "color": [30, 13, 3.4],
        },
        [
            GRAVITY,
            do("drag", 1.6),
            do("scale_color", curve("cooling")),
            do("scale_size", curve("thin")),
            floor(0.45, 0.15),
        ],
    )


SAMPLE = Sample(
    "Sparks",
    "Attacks",
    ["metal", "impact", "burst"],
    {
        "duration": 0.9,
        "loop": False,
        "seed": 67,
        "bounds": {"min": [-110, -120, -30], "max": [390, 190, 310]},
        "curves": {
            "cooling": smooth([0, 1, 1, 1], [0.45, 1, 0.5, 0.2], [1, 0.3, 0.05, 0.02]),
            "thin": smooth([0, 1], [0.6, 0.8], [1, 0.2]),
            "snap": linear([0, 1], [0.5, 0.8], [1, 0]),
            "lamp": linear([0, 1.5], [0.2, 1], [1, 0]),
            "puff": smooth([0, 0], [0.15, 0.3], [1, 0]),
            "open": smooth([0, 0.4], [1, 1.5]),
        },
        "phases": [{"id": "hit", "kind": "impact", "start": 0, "duration": 0.9}],
        "emitters": [
            emitter(
                "wisp",
                "hit",
                {"count": 4},
                chance(0.5, 0.85),
                sprite("wisp"),
                {
                    "position": [10, 0, 112],
                    "velocity": [cone([1, 0.2, 0.7], 30, chance(60, 150))],
                    "size": chance(40, 70),
                    "rotation": chance(-180, 180),
                    "color": [0.3, 0.29, 0.28],
                },
                [do("drag", 3), do("scale_size", curve("open"))],
            ),
            spark("fan", (26, 36), (0.3, 0.75), 26, (380, 1050), (1.6, 3.6)),
            spark("strays", (10, 15), (0.55, 0.9), 75, (120, 420), (1.4, 2.8)),
            emitter(
                "flash",
                "hit",
                {"count": 1},
                0.07,
                [sprite("flash", sort="none"), LAMP],
                {"position": [0, 0, 112], "size": 110, "color": [7, 4, 1.7]},
                [do("scale_opacity", curve("snap"))],
                importance="important",
            ),
        ],
        "materials": {
            "spark": glow(1.0, 3),
            "flash": glow(3.2, 20),
            "wisp": smoke_material(0.3, curve("puff"), soft=20),
        },
        "tiers": {"low": {"spawn_scale": 0.5, "disable": ["wisp"]}, "medium": {"spawn_scale": 0.8}},
    },
)
