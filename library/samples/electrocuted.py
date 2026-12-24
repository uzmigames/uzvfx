"""What still runs through a creature after a stroke: it crawls over the skin, leaps to the floor, and smokes."""

from library import lightning
from library.creature import SURFACE, breath, cover, electric, given_off, state, while_held
from library.kit import bolt_material, chance, cone, curve, linear, outward, sprite
from library.lightning import PALE, SMOKE, UP, burn, sparks

SAMPLE = state(
    "Electrocuted",
    ["lightning"],
    271,
    ([-120, -140, -90], [150, 160, 440]),
    [
        cover("current"),
        given_off(
            "over_body",
            {"rate": 20},
            chance(0.06, 0.18),
            sprite("cling", facing="velocity", sort="none"),
            {"velocity": [outward(0.6), cone(UP, 60, 1)], "size": chance(30, 95), "opacity": chance(0.35, 1)},
        ),
        given_off(
            "to_floor",
            {"rate": 4},
            chance(0.08, 0.16),
            sprite("downward", facing="velocity", pivot=[0.5, 0], sort="none"),
            {
                "shape": {"kind": "disc", "radius": 14},
                "position": [0, 0, 78],
                "velocity": [cone([0, 0, -1], 42, 1)],
                "size": {"width": chance(35, 70), "height": chance(82, 112)},
            },
        ),
        given_off(
            "light",
            {"rate": 8},
            chance(0.07, 0.2),
            {"kind": "light", "color": PALE, "intensity": curve("flicker"), "radius": 420},
            {"position": [0, 0, 110], "shape": {"kind": "disc", "radius": 95, "inner_radius": 65}},
        ),
        while_held(
            burn(
                "under_feet",
                "held",
                {"rate": 1.2},
                chance(90, 170),
                1.6,
                {"shape": {"kind": "disc", "radius": 50}},
            )
        ),
        while_held(sparks("drops", "held", {"rate": 10}, (60, 260), 80, {"shape": SURFACE})),
        breath("smoke", 6, (34, 66), SMOKE, {"opacity": 0.45}),
    ],
    {**lightning.CURVES, "flicker": linear([0, 1], [0.15, 7], [0.5, 2.5], [1, 0])},
    {
        **lightning.MATERIALS,
        "current": electric(),
        "downward": bolt_material([12, 13.5, 17], [0.4, 0.53, 0.8], curve("cling"), rate=24),
    },
    group="Lightning",
)
