"""Calm snow over ten by ten metres: small flakes far, large soft ones near, and powder that the air lifts."""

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
    noise,
    smoke_material,
    smooth,
    sprite,
)

HALF = 500


def flakes(name: str, rate: float, size: tuple[float, float], speed: tuple[float, float], bright: float) -> Json:
    return emitter(
        name,
        "fall",
        {"rate": rate},
        chance(5, 7),
        sprite("flake", sort="none"),
        {
            "shape": {"kind": "box", "size": [HALF * 2, HALF * 2, 760]},
            "position": [-60, -20, 470],
            "velocity": [cone([0.22, 0.08, -1], 9, chance(*speed))],
            "size": chance(*size),
            "color": [bright, bright * 1.03, bright * 1.1],
            "opacity": chance(0.5, 1),
        },
        [
            noise(46, 0.006, [12, 4, 0]),
            do("limit_speed", speed[1] * 1.25),
            do("scale_opacity", curve("show")),
            floor(0, 4),
        ],
    )


SAMPLE = Sample(
    "Snow",
    "Biomes",
    ["weather", "cold", "loop"],
    {
        "duration": 6,
        "loop": True,
        "seed": 37,
        "bounds": {"min": [-1060, -1260, -290], "max": [1280, 1160, 1250]},
        "curves": {
            "show": smooth([0, 0], [0.12, 1], [0.85, 1], [1, 0]),
            "gust": smooth([0, 0], [0.3, 0.15], [1, 0]),
        },
        "phases": [{"id": "fall", "kind": "sustain", "start": 0, "duration": 6}],
        "emitters": [
            emitter(
                "powder",
                "fall",
                {"rate": 3},
                chance(2.4, 3.6),
                sprite("powder"),
                {
                    "shape": {"kind": "box", "size": [HALF * 1.6, HALF * 1.6, 10]},
                    "position": [-60, 0, 22],
                    "velocity": [cone([1, 0.35, 0.05], 8, chance(60, 110))],
                    "size": {"width": chance(340, 520), "height": chance(80, 130)},
                    "color": [0.82, 0.87, 0.95],
                },
            ),
            flakes("far_flakes", 190, (1.8, 3.2), (65, 105), 0.75),
            flakes("near_flakes", 46, (3.4, 6), (80, 125), 0.95),
        ],
        "materials": {
            "flake": {**glow(0.55, 3), "blend": "alpha"},
            "powder": smoke_material(
                0.34, curve("gust"), channel="edge", tile=0.5, speed=[0.1, 0], softness=0.5, soft=40
            ),
        },
        "tiers": {"low": {"spawn_scale": 0.4, "disable": ["powder"]}, "medium": {"spawn_scale": 0.7}},
    },
)
