"""Fog that lies on the floor of a cave or a swamp: a volume with hills and holes, and wisps that rise from it."""

from library.kit import (
    Sample,
    book_material,
    chance,
    cone,
    curve,
    do,
    emitter,
    number,
    parameter,
    smooth,
    sprite,
    use,
)

SAMPLE = Sample(
    "Ground fog",
    "Biomes",
    ["fog", "loop", "level"],
    {
        "duration": 8,
        "loop": True,
        "seed": 31,
        "bounds": {"min": [-1250, -1250, -500], "max": [1250, 1250, 620]},
        "parameters": {"density": number(1, 0, 1, "How much the fog hides.")},
        "curves": {
            "stay": smooth([0, 0], [0.5, 1], [1, 0]),
            "wisp": smooth([0, 0], [0.35, 0.22], [1, 0]),
            "spread": smooth([0, 0.8], [1, 1.25]),
        },
        "phases": [{"id": "lie", "kind": "sustain", "start": 0, "duration": 8}],
        "emitters": [
            emitter(
                "bank",
                "lie",
                {"rate": 0.25},
                8,
                {"kind": "volume", "material": "bank", "height": 100},
                {"size": 2400, "color": [0.66, 0.74, 0.82], "opacity": parameter("density")},
                importance="gameplay",
            ),
            emitter(
                "wisps",
                "lie",
                {"rate": 1.6},
                chance(4, 6),
                sprite("wisp", pivot=[0.5, 0.25]),
                {
                    "shape": {"kind": "disc", "radius": 480},
                    "position": [0, 0, 10],
                    "velocity": [cone([0.8, 0.3, 0.35], 14, chance(16, 34))],
                    "size": {"width": chance(380, 620), "height": chance(260, 420)},
                    "start_frame": chance(0, 16),
                    "color": [0.66, 0.74, 0.82],
                    "opacity": parameter("density"),
                },
                [do("scale_size", curve("spread"))],
            ),
        ],
        "materials": {
            "bank": {
                "blend": "cover",
                "lighting": "lit",
                "layers": [
                    use(
                        "mist",
                        map={"texture": "smoke", "channel": "noise"},
                        density=1.5,
                        tile=[2.6, 2.6],
                        speed=[0.024, 0.009],
                    ),
                    use("opacity", value=curve("stay")),
                ],
            },
            "wisp": book_material("fog", curve("wisp"), relief=1.2, soft=60, edge=0.6),
        },
        "tiers": {"low": {"spawn_scale": 0.6, "disable": ["wisps"]}, "medium": {"spawn_scale": 0.8}},
    },
)
