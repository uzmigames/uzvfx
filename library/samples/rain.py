"""Heavy rain over ten by ten metres: near and far drops, rings and small crowns on the floor, and a low mist."""

from library.kit import (
    Json,
    Sample,
    chance,
    cone,
    curve,
    do,
    drop_material,
    emitter,
    smoke_material,
    smooth,
    sprite,
    use,
)

DOWN = [0.09, 0.03, -1]
TOP, HALF = 900, 500


def drops(name: str, rate: float, speed: float, width: float, stretch: float, opacity: float) -> Json:
    """They fall at the speed that rain reaches by itself, and live until the floor."""
    return emitter(
        name,
        "fall",
        {"rate": rate},
        round(TOP / speed * 1.004, 3),
        sprite("drop", facing="velocity", stretch=stretch, sort="none"),
        {
            "shape": {"kind": "box", "size": [HALF * 2, HALF * 2, 0]},
            "position": [-40, -14, TOP],
            "velocity": [cone(DOWN, 0.6, speed)],
            "size": {"width": width, "height": 4},
            "opacity": chance(opacity * 0.5, opacity),
            "color": [0.62, 0.7, 0.8],
        },
    )


SAMPLE = Sample(
    "Rain",
    "Biomes",
    ["weather", "water", "loop"],
    {
        "duration": 4,
        "loop": True,
        "seed": 23,
        "bounds": {"min": [-800, -800, -320], "max": [860, 820, 960]},
        "curves": {
            "open": smooth([0, 0.12], [0.35, 0.7], [1, 1]),
            "leave": smooth([0, 1], [0.3, 0.7], [1, 0]),
            "mist": smooth([0, 0], [0.3, 0.3], [0.7, 0.3], [1, 0]),
        },
        "phases": [{"id": "fall", "kind": "sustain", "start": 0, "duration": 4}],
        "emitters": [
            emitter(
                "mist",
                "fall",
                {"rate": 9},
                chance(2.4, 3.4),
                sprite("mist"),
                {
                    "shape": {"kind": "box", "size": [HALF * 1.7, HALF * 1.7, 20]},
                    "position": [0, 0, 26],
                    "velocity": [cone([1, 0.35, 0], 10, chance(12, 32))],
                    "size": {"width": chance(420, 620), "height": chance(150, 220)},
                    "color": [0.62, 0.68, 0.76],
                },
            ),
            emitter(
                "rings",
                "fall",
                {"rate": 420},
                chance(0.22, 0.42),
                sprite("ring", facing="ground", sort="none"),
                {
                    "shape": {"kind": "box", "size": [HALF * 2, HALF * 2, 0]},
                    "position": [0, 0, 0.8],
                    "size": chance(9, 24),
                    "color": [0.5, 0.56, 0.64],
                    "opacity": chance(0.25, 0.7),
                },
                [do("scale_size", curve("open"))],
            ),
            emitter(
                "crowns",
                "fall",
                {"rate": 380},
                chance(0.14, 0.26),
                sprite("drop", facing="velocity", stretch=0.028, sort="none"),
                {
                    "shape": {"kind": "box", "size": [HALF * 2, HALF * 2, 0]},
                    "position": [0, 0, 1],
                    "velocity": [cone([0, 0, 1], 38, chance(60, 150))],
                    "size": {"width": chance(0.8, 1.5), "height": 1.5},
                    "color": [0.66, 0.74, 0.84],
                    "opacity": chance(0.3, 0.8),
                },
                [do("acceleration", [0, 0, -980])],
            ),
            drops("far_drops", 900, 760, 1.0, 0.055, 0.4),
            drops("near_drops", 260, 980, 1.7, 0.07, 0.6),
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
            "mist": smoke_material(0.2, curve("mist"), tile=0.4, soft=70, softness=0.9),
        },
        "tiers": {
            "low": {"spawn_scale": 0.4, "disable": ["mist", "crowns"]},
            "medium": {"spawn_scale": 0.7},
        },
    },
)
