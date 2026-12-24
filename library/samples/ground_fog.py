"""Fog that lies on the floor of a cave or a swamp: wide slow banks, a thin sheet, and wisps that rise from it."""

from library.kit import Sample, chance, cone, curve, emitter, noise, number, parameter, smoke_material, smooth, sprite

SAMPLE = Sample(
    "Ground fog",
    "Biomes",
    ["fog", "loop", "level"],
    {
        "duration": 8,
        "loop": True,
        "seed": 31,
        "bounds": {"min": [-1040, -1250, -800], "max": [1520, 1310, 750]},
        "parameters": {"density": number(1, 0, 1, "How much the fog hides.")},
        "curves": {
            "drift": smooth([0, 0], [0.22, 0.3], [0.72, 0.3], [1, 0]),
            "wisp": smooth([0, 0], [0.3, 0.3], [1, 0]),
            "wear": smooth([0, 0.42], [0.35, 0.22], [1, 0.62]),
            "spread": smooth([0, 0.8], [1, 1.25]),
        },
        "phases": [{"id": "lie", "kind": "sustain", "start": 0, "duration": 8}],
        "emitters": [
            emitter(
                "banks",
                "lie",
                {"rate": 13},
                chance(5.5, 8),
                sprite("bank"),
                {
                    "shape": {"kind": "disc", "radius": 620},
                    "position": [0, 0, 34],
                    "velocity": [cone([1, 0.4, 0], 16, chance(14, 38))],
                    "size": {"width": chance(400, 660), "height": chance(150, 230)},
                    "rotation": chance(-6, 6),
                    "color": [0.62, 0.7, 0.78],
                    "opacity": parameter("density"),
                },
                [noise(9, 0.004), {"module": "scale_size", "value": curve("spread")}],
            ),
            emitter(
                "sheet",
                "lie",
                {"rate": 3.5},
                chance(6, 8),
                sprite("sheet", facing="ground", sort="none"),
                {
                    "shape": {"kind": "disc", "radius": 420},
                    "position": [0, 0, 12],
                    "velocity": [cone([1, 0.4, 0], 8, chance(10, 24))],
                    "size": chance(480, 700),
                    "rotation": chance(-180, 180),
                    "color": [0.5, 0.58, 0.66],
                    "opacity": parameter("density"),
                },
            ),
            emitter(
                "wisps",
                "lie",
                {"rate": 4},
                chance(3.5, 5.5),
                sprite("wisp"),
                {
                    "shape": {"kind": "disc", "radius": 460},
                    "position": [0, 0, 60],
                    "velocity": [cone([0.6, 0.3, 1], 20, chance(14, 30))],
                    "size": {"width": chance(110, 190), "height": chance(120, 210)},
                    "rotation": chance(-40, 40),
                    "color": [0.66, 0.74, 0.82],
                    "opacity": parameter("density"),
                },
                [noise(26, 0.007, [0, 0, 8])],
            ),
        ],
        "materials": {
            "bank": smoke_material(
                curve("wear"), curve("drift"), tile=0.32, speed=[0.012, 0.004], softness=0.75, soft=90
            ),
            "sheet": smoke_material(
                curve("wear"), curve("drift"), tile=0.7, speed=[0.01, 0.006], softness=0.7, soft=10
            ),
            "wisp": smoke_material(curve("wear"), curve("wisp"), channel="edge", tile=0.4, softness=0.7, soft=60),
        },
        "tiers": {"low": {"spawn_scale": 0.6, "disable": ["wisps"]}, "medium": {"spawn_scale": 0.8}},
    },
)
