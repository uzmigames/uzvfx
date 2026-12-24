"""Heavy rain over ten by ten metres: near and far drops, rings and small crowns on the floor, and a low mist."""

from library.kit import (
    Json,
    Sample,
    born,
    chance,
    cone,
    curve,
    do,
    drop_material,
    emitter,
    mist_material,
    ripple_material,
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
        sprite("streak", facing="velocity", stretch=stretch, sort="none"),
        {
            "shape": {"kind": "box", "size": [HALF * 2, HALF * 2, 0]},
            "position": [-40, -14, TOP],
            "velocity": [cone(DOWN, 0.6, speed)],
            "size": {"width": width, "height": 4},
            "opacity": chance(opacity * 0.5, opacity),
            "color": [1.5, 1.7, 1.9],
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
        "bounds": {"min": [-680, -680, -60], "max": [680, 680, 1000]},
        "curves": {
            "open": smooth([0, 0.12], [0.35, 0.7], [1, 1]),
            "leave": smooth([0, 1], [0.3, 0.7], [1, 0]),
            "mist": smooth([0, 0], [0.5, 1], [1, 0]),
        },
        "phases": [{"id": "fall", "kind": "sustain", "start": 0, "duration": 4}],
        "emitters": [
            emitter(
                "mist",
                "fall",
                {"rate": 0.5},
                4,
                {"kind": "volume", "material": "mist", "height": 45},
                {"size": HALF * 2.6, "color": [0.62, 0.68, 0.76]},
            ),
            emitter(
                "rings",
                "fall",
                born("near_drops", "death", 1),
                chance(0.22, 0.42),
                sprite("ring", facing="ground", sort="none"),
                {
                    "position": [0, 0, 0.8],
                    "size": chance(14, 34),
                },
                [do("scale_size", curve("open"))],
            ),
            emitter(
                "crowns",
                "fall",
                born("near_drops", "death", 2),
                chance(0.14, 0.26),
                sprite("drop", facing="velocity", stretch=0.028, sort="none"),
                {
                    "position": [0, 0, 1],
                    "velocity": [cone([0, 0, 1], 38, chance(60, 150))],
                    "size": {"width": chance(0.8, 1.5), "height": 1.5},
                    "color": [0.66, 0.74, 0.84],
                    "opacity": chance(0.3, 0.8),
                },
                [do("acceleration", [0, 0, -980])],
            ),
            drops("far_drops", 900, 760, 1.7, 0.09, 0.6),
            drops("near_drops", 330, 980, 2.6, 0.1, 0.8),
        ],
        "materials": {
            "drop": drop_material(),
            # So thin and fast that it is a line of light: it scatters what comes from behind, and hides little.
            "streak": {
                "blend": "cover",
                "lighting": "lit",
                "layers": [
                    use("mask", map={"texture": "drop", "channel": "mask"}, bend=0),
                    use("soft_depth", distance=3),
                    use("coverage", value=0.35),
                ],
            },
            "ring": ripple_material(curve("leave")),
            "mist": mist_material(0.3, curve("mist"), tile=1.2, speed=[0.05, 0.02]),
        },
        "tiers": {
            "low": {"spawn_scale": 0.4, "disable": ["mist", "crowns"]},
            "medium": {"spawn_scale": 0.7},
        },
    },
)
