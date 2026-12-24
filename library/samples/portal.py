"""A standing gate of dark energy: a turning disc that bends what is behind, a burning rim, motes that fall into it."""

from library.kit import (
    STAY,
    Json,
    Sample,
    chance,
    cone,
    curve,
    do,
    emitter,
    glow,
    noise,
    number,
    parameter,
    read,
    smooth,
    sprite,
    use,
)

HEART = [0, 0, 150]


def swirl(tile: list[float], speed: list[float], bright: Json, offset: float, cover: float) -> Json:
    return {
        "blend": "cover",
        "layers": [
            use(
                "wobble",
                noise={"texture": "smoke", "channel": "noise"},
                tile=[0.8, 0.8],
                speed=[0.03, 0.05],
                strength=0.35,
            ),
            use("scroll", tile=tile, speed=speed),
            read("smoke", "edge"),
            use("radial_mask", stretch=[1, 1], power=0.5),
            use("erosion", threshold=0.16, softness=0.5),
            use("ramp", gradient={"texture": "ramp_arcane"}, intensity=bright, offset=offset),
            use("coverage", value=cover),
        ],
    }


SAMPLE = Sample(
    "Portal",
    "Spells",
    ["magic", "arcane", "loop"],
    {
        "duration": 4,
        "loop": True,
        "seed": 83,
        "bounds": {"min": [-330, -330, -180], "max": [330, 330, 480]},
        "parameters": {"power": number(1.3, 0, 5, "Brightness of the gate.")},
        "curves": {
            "stay": STAY,
            "show": smooth([0, 0], [0.2, 1], [0.8, 1], [1, 0]),
            "gather": smooth([0, 1], [0.7, 0.7], [1, 0.1]),
            "pulse": smooth([0, 2.4], [0.25, 3.2], [0.5, 2.2], [0.75, 3.4], [1, 2.4]),
        },
        "phases": [{"id": "open", "kind": "sustain", "start": 0, "duration": 4}],
        "emitters": [
            emitter(
                "bend",
                "open",
                {"rate": 0.5},
                4,
                sprite("bend", sort="none"),
                {"position": HEART, "size": {"width": 300, "height": 380}},
                [do("scale_opacity", curve("stay"))],
                space="local",
            ),
            emitter(
                "deep",
                "open",
                {"rate": 2.5},
                chance(1.8, 2.6),
                sprite("deep", sort="age"),
                {
                    "position": HEART,
                    "size": {"width": chance(190, 220), "height": chance(260, 300)},
                    "rotation": chance(-12, 12),
                    "color": [0.8, 0.8, 1],
                },
                [do("scale_opacity", curve("show"))],
                space="local",
                importance="important",
            ),
            emitter(
                "rim",
                "open",
                {"rate": 4},
                chance(0.9, 1.4),
                sprite("rim", sort="none"),
                {
                    "position": HEART,
                    "size": {"width": chance(228, 262), "height": chance(312, 350)},
                    "rotation": chance(-10, 10),
                },
                [do("scale_opacity", curve("show"))],
                space="local",
                importance="important",
            ),
            emitter(
                "motes",
                "open",
                {"rate": 38},
                chance(0.9, 1.6),
                sprite("mote", facing="velocity", stretch=0.05, sort="none"),
                {
                    "shape": {"kind": "sphere", "radius": 240, "inner_radius": 170},
                    "position": HEART,
                    "velocity": [cone([0, 0, 1], 180, chance(10, 60))],
                    "size": chance(3, 6),
                    "color": [3.2, 1.7, 9],
                },
                [
                    {"module": "attract", "target": HEART, "strength": 330},
                    {"module": "vortex", "center": HEART, "axis": [0, 1, 0], "strength": 260},
                    noise(120, 0.01),
                    do("drag", 0.7),
                    do("scale_size", curve("gather")),
                    do("scale_opacity", curve("show")),
                ],
                space="local",
            ),
            emitter(
                "light",
                "open",
                {"count": 1},
                4,
                {"kind": "light", "color": [0.45, 0.22, 1], "intensity": curve("pulse"), "radius": 620},
                {"position": [0, 60, 130]},
                space="local",
            ),
        ],
        "materials": {
            "deep": swirl([0.9, 0.7], [0.08, -0.12], parameter("power"), -0.22, 0.95),
            "rim": {
                "blend": "additive",
                "layers": [
                    use("scroll", tile=[1.1, 1.1], speed=[0.25, 0.35]),
                    read("smoke", "noise_fine"),
                    use("mask", map={"texture": "rings", "channel": "edge"}, bend=0.09),
                    use("erosion", threshold=0.1, softness=0.7),
                    use("ramp", gradient={"texture": "ramp_arcane"}, intensity=parameter("power"), offset=-0.16),
                ],
            },
            "bend": {
                "blend": "distort",
                "layers": [
                    use("scroll", tile=[1, 1], speed=[0.12, 0.2]),
                    read("flow", "distort_x"),
                    use("radial_mask", stretch=[1, 1], power=0.5),
                    use("refraction", strength=16),
                ],
            },
            "mote": glow(1.4, 6),
        },
        "tiers": {"low": {"spawn_scale": 0.6, "disable": ["bend"]}, "medium": {"spawn_scale": 0.8}},
    },
    importance="important",
)
