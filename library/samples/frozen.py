"""A frozen creature: rime climbs it from the feet, ice grows out of the skin, cold air falls. When it is broken, the
body goes with the ice."""

from library.creature import GRAVITY, UP, breath, cover, given_off, iced, state, torch
from library.kit import (
    book_material,
    carved_material,
    chance,
    cone,
    curve,
    do,
    emitter,
    floor,
    outward,
    read,
    smooth,
    sprite,
    use,
)

ICE, COLD = [0.56, 0.62, 0.65], [0.46, 0.5, 0.53]
SPIKE = {"kind": "mesh", "mesh": "ice_cluster", "material": "ice_cluster", "facing": "velocity"}
BREAKS = {"id": "breaks", "kind": "dissipation", "start": {"event": "shatter"}, "duration": 1}

SAMPLE = state(
    "Frozen",
    ["ice"],
    313,
    ([-340, -300, -160], [310, 450, 320]),
    [
        cover("rime"),
        given_off(
            "spikes",
            {"rate": 9},
            chance(2.6, 4),
            SPIKE,
            {
                "velocity": [outward(0.4), cone(UP, 60, 0.15)],
                "orientation": {"random": [[-25, -112, 0], [25, -68, 0]]},
                "scale": chance(0.03, 0.075),
                "color": ICE,
            },
            [do("scale_size", curve("grown"))],
        ),
        given_off(
            "icicles",
            {"rate": 34},
            chance(3, 4),
            {"kind": "mesh", "mesh": "icicle", "material": "icicle"},
            {
                "scale": chance(0.06, 0.24),
                "orientation": {"random": [[-4, -4, 0], [4, 4, 360]]},
                "color": [0.34, 0.41, 0.45],
            },
            [do("scale_size", curve("grown"))],
        ),
        given_off(
            "foot",
            {"rate": 2.2},
            chance(3, 4),
            {"kind": "mesh", "mesh": "ice_cluster", "material": "ice_cluster"},
            {
                "shape": {"kind": "disc", "radius": 34, "inner_radius": 14},
                "position": [0, 0, -3],
                "scale": chance(0.16, 0.3),
                "orientation": {"random": [[0, 0, 0], [0, 0, 360]]},
                "color": ICE,
            },
            [do("scale_size", curve("grown"))],
        ),
        given_off(
            "ground",
            {"rate": 1.25},
            4,
            {"kind": "decal", "material": "frost", "depth": 20},
            {"shape": {"kind": "point"}, "size": 210, "rotation": chance(0, 360)},
        ),
        breath(
            "cold",
            10,
            (40, 85),
            COLD,
            {"velocity": [outward(chance(6, 26)), cone([0, 0, -1], 30, chance(14, 50))], "opacity": 0.3},
        ),
        emitter(
            "pieces",
            "breaks",
            {"count": 58},
            chance(1.1, 1.9),
            {"kind": "mesh", "mesh": "splinter", "material": "ice_splinter"},
            {
                "shape": {"kind": "surface", "mesh": "ghoul"},
                "velocity": [outward(chance(60, 330)), cone(UP, 50, chance(30, 260))],
                "scale": chance(0.14, 0.62),
                "orientation": {"random": [[0, 0, 0], [360, 360, 360]]},
                "color": ICE,
            },
            [GRAVITY, do("spin", chance(-420, 420)), do("scale_size", curve("whole")), floor(0.25, 0.4, 4)],
            importance="gameplay",
        ),
        emitter(
            "flesh",
            "breaks",
            {"count": 26},
            chance(1.3, 2),
            {"kind": "mesh", "mesh": "splinter", "material": "splinter"},
            {
                "shape": {"kind": "surface", "mesh": "ghoul"},
                "velocity": [outward(chance(40, 240)), cone(UP, 50, chance(20, 200))],
                "scale": chance(0.25, 0.8),
                "orientation": {"random": [[0, 0, 0], [360, 360, 360]]},
                "color": [0.15, 0.11, 0.1],
            },
            [GRAVITY, do("spin", chance(-420, 420)), do("scale_size", curve("whole")), floor(0.2, 0.5, 5)],
            importance="important",
        ),
        emitter(
            "cloud",
            "breaks",
            {"count": 11},
            chance(0.7, 1.3),
            sprite("smoke"),
            {
                "shape": {"kind": "surface", "mesh": "ghoul"},
                "velocity": [outward(chance(60, 240))],
                "size": chance(70, 140),
                "rotation": chance(-180, 180),
                "color": COLD,
                "opacity": 0.6,
            },
            [do("drag", 3), do("scale_size", curve("roll"))],
        ),
    ],
    {
        "grown": smooth([0, 0], [0.12, 0.9], [0.22, 1], [0.85, 1], [1, 0]),
        "frosted": smooth([0, 0], [0.4, 0.34], [0.6, 0.34], [1, 0]),
    },
    {
        "rime": iced(),
        "icicle": {
            "blend": "solid",
            "lighting": "lit",
            "layers": [use("gloss", least=0.9, most=0.9), use("rim", color=[0.09, 0.115, 0.13], power=2, inside=0.12)],
        },
        "ice_splinter": carved_material("splinter", rim=[0.05, 0.065, 0.075], inside=0.05, shine=1.4),
        "ice_cluster": carved_material("ice_cluster", rim=[0.05, 0.065, 0.075], inside=0.05, shine=1.4),
        "splinter": carved_material("splinter"),
        "frost": {
            "blend": "alpha",
            "lighting": "lit",
            "layers": [
                use("scroll", tile=[1.7, 1.7], speed=[0, 0]),
                read("hide", "noise"),
                use("radial_mask", stretch=[1, 1], power=0.8),
                use("erosion", threshold=0.22, softness=0.3),
                use("opacity", value=curve("frosted")),
            ],
        },
        "smoke": book_material("puff", curve("thin"), pace=0.62, soft=30),
    },
    group="Ice",
    phases=[BREAKS],
    lamp=torch(color=(0.86, 0.92, 1)),
)
