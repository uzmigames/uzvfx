"""Roots with thorns that tear the ground open in a spreading ring, hold what stands there, and wither."""

from library.kit import (
    Json,
    Sample,
    book_material,
    carved_material,
    chance,
    cone,
    curve,
    do,
    emitter,
    floor,
    glow,
    linear,
    noise,
    outward,
    read,
    smooth,
    sprite,
    use,
)

UP = [0, 0, 1]
GRAVITY = do("acceleration", [0, 0, -980])


def roots(name: str, count: int, delay: float, inner: float, outer: float, scale: tuple[float, float]) -> Json:
    return emitter(
        name,
        "burst",
        {"count": count, "delay": delay},
        chance(1.9, 2.3),
        {"kind": "mesh", "mesh": "thorns", "material": "root"},
        {
            "shape": {"kind": "disc", "radius": outer, "inner_radius": inner},
            "position": [0, 0, -14],
            "scale": chance(*scale),
            "orientation": {"random": [[-16, -16, 0], [16, 16, 360]]},
            "color": [0.13, 0.085, 0.055],
        },
        [do("scale_size", curve("shoot"))],
        importance="important",
    )


def clods(name: str, delay: float, radius: float, count: int) -> Json:
    return emitter(
        name,
        "burst",
        {"count": count, "delay": delay},
        chance(0.8, 1.4),
        {"kind": "mesh", "mesh": "slab", "material": "clod"},
        {
            "shape": {"kind": "disc", "radius": radius, "inner_radius": radius * 0.6},
            "position": [0, 0, 6],
            "velocity": [outward(chance(40, 170)), cone(UP, 26, chance(220, 520))],
            "scale": chance(0.1, 0.32),
            "orientation": {"random": [[0, 0, 0], [360, 360, 360]]},
            "color": [0.12, 0.09, 0.065],
        },
        [GRAVITY, do("spin", chance(-520, 520)), do("scale_size", curve("whole")), floor(0.15, 0.7, 5)],
    )


def dust(name: str, delay: float, radius: float, count: int) -> Json:
    return emitter(
        name,
        "burst",
        {"count": count, "delay": delay},
        chance(0.7, 1.4),
        sprite("dust"),
        {
            "shape": {"kind": "disc", "radius": radius, "inner_radius": radius * 0.7},
            "position": [0, 0, 26],
            "velocity": [outward(chance(120, 420)), cone(UP, 30, chance(40, 160))],
            "size": chance(120, 220),
            "rotation": chance(-180, 180),
            "color": [0.24, 0.19, 0.14],
        },
        [do("drag", 3.4), do("spin", chance(-40, 40)), do("scale_size", curve("roll"))],
    )


SAMPLE = Sample(
    "Thorn burst",
    "Spells",
    ["nature", "burst", "area", "control"],
    {
        "duration": 2.7,
        "loop": False,
        "seed": 211,
        "bounds": {"min": [-590, -540, -490], "max": [530, 580, 490]},
        "curves": {
            "shoot": smooth([0, 0.03], [0.05, 0.7], [0.085, 1.1], [0.13, 1], [0.84, 0.97], [1, 0.02]),
            "roll": smooth([0, 0.5], [0.3, 1], [1, 1.5]),
            "thin": smooth([0, 0.85], [0.3, 0.55], [1, 0]),
            "whole": smooth([0, 1], [0.8, 1], [1, 0]),
            "sap": smooth([0, 0.3], [0.12, 0.2], [0.6, 0.13], [0.85, 0.05], [1, -0.25]),
            "open": smooth([0, 0], [0.08, 1], [0.75, 0.9], [1, 0]),
            "spread": smooth([0, 0.3], [0.15, 0.9], [1, 1]),
            "drift": smooth([0, 0], [0.2, 1], [1, 0]),
            "lamp": linear([0, 5], [0.2, 2.4], [1, 0]),
        },
        "phases": [{"id": "burst", "kind": "impact", "start": 0, "duration": 0.5}],
        "emitters": [
            emitter(
                "torn",
                "burst",
                {"count": 1},
                2.6,
                {"kind": "decal", "material": "torn", "depth": 25},
                {"size": 780, "rotation": chance(0, 360), "color": [0.009, 0.0085, 0.0075]},
                [do("scale_size", curve("spread"))],
            ),
            roots("heart", 1, 0, 0, 1, (1.25, 1.35)),
            roots("inner", 5, 0.09, 110, 160, (0.85, 1.1)),
            roots("outer", 9, 0.2, 230, 300, (0.5, 0.8)),
            emitter(
                "earth",
                "burst",
                {"count": 1},
                0.95,
                sprite("earth", pivot=[0.5, 0.045]),
                {"size": 430, "color": [0.15, 0.115, 0.085]},
                importance="important",
            ),
            clods("clods_heart", 0, 50, 10),
            clods("clods_inner", 0.09, 160, 14),
            clods("clods_outer", 0.2, 300, 18),
            dust("dust_heart", 0, 60, 5),
            dust("dust_inner", 0.09, 160, 9),
            dust("dust_outer", 0.2, 290, 14),
            emitter(
                "spores",
                "burst",
                {"count": 60, "delay": 0.1},
                chance(0.9, 2),
                sprite("spore", sort="none"),
                {
                    "shape": {"kind": "disc", "radius": 280},
                    "position": [0, 0, 30],
                    "velocity": [cone(UP, 50, chance(40, 240))],
                    "size": chance(2, 4.6),
                    "color": [0.5, 0.46, 0.3],
                },
                [noise(240, 0.012), do("drag", 1.4), do("scale_opacity", curve("drift"))],
            ),
            emitter(
                "light",
                "burst",
                {"count": 1},
                1.5,
                {"kind": "light", "color": [1, 0.8, 0.55], "intensity": curve("lamp"), "radius": 620},
                {"position": [0, 0, 260]},
            ),
        ],
        "materials": {
            "root": carved_material(
                "thorns", seams=[1.1, 0.55, 0.1], level=curve("sap"), flicker=0.5, gloss=(0.15, 0.5)
            ),
            "clod": carved_material("slab"),
            "earth": book_material("splash", curve("thin"), pace=0.62, relief=1.5, shade=0.8, soft=14),
            "dust": book_material("puff", curve("thin"), pace=0.62, soft=50),
            "torn": {
                "blend": "alpha",
                "layers": [
                    use("scroll", tile=[1.3, 1.3], speed=[0, 0]),
                    read("smoke", "noise"),
                    use("radial_mask", stretch=[1, 1], power=0.6),
                    use("erosion", threshold=0.25, softness=0.35),
                    use("opacity", value=curve("open")),
                ],
            },
            "spore": glow(1.5, 5),
        },
        "tiers": {"low": {"spawn_scale": 0.5, "disable": ["spores"]}, "medium": {"spawn_scale": 0.8}},
    },
    importance="gameplay",
)
