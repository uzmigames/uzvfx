"""A spark that takes up what it crosses. It leaves as lightning alone. Through fire it burns on its way and bursts in
flames, through ice it sheds splinters and breaks into a crown of ice, and with both the one boils the other: a cloud of
steam with the lightning still in it. What it hit carries the marks of all that it brought.

The game says what the spark has met, by `fire` and `ice`. The effect stands on the creature that is hit, and the spark
comes from in front of it."""

from typing import Any

from library import lightning
from library.creature import BODY, HIDE, SURFACE, TALL, charred, creature, electric, iced, torch
from library.kit import (
    Json,
    book_material,
    born,
    carved_material,
    chance,
    cone,
    curve,
    do,
    emitter,
    floor,
    gathered,
    glow,
    linear,
    number,
    outward,
    read,
    share,
    smooth,
    sprite,
    use,
)
from library.lightning import GRAVITY, PALE, UP, burn, burst, sparks

START, END, HEART = 370, 16, 112  # where it leaves and hits on the way, and how high it flies
HIT, LASTS = 0.95, 5.0  # seconds
FAST = (START - END) / HIT
FIRE_AT, ICE_AT = 262, 138
ORANGE = [1, 0.42, 0.14]
SOOT, ICE, COLD, STEAM = [0.045, 0.04, 0.037], [0.48, 0.6, 0.68], [0.46, 0.5, 0.53], [0.6, 0.6, 0.59]
HERE = [END, 0, HEART]
BELOW = [0, 0, 2 - HEART]  # the floor under the spark

FIRE, FROST = share("fire"), share("ice")
LESS_FIRE = share("ice", 1.5, 0)  # ice leaves a third of the flames


def passes(at: float) -> float:
    """When the spark is there, as a share of the whole."""
    return (START - at) / FAST / LASTS


def only(what: Json, *shares: Json) -> Json:
    return {**what, "share": list(shares)}


def flames(
    name: str, phase: str, spawn: Json, life: Any, init: Json, shares: list[Json], stand_in: bool = False
) -> Json:
    return emitter(
        name,
        phase,
        spawn,
        life,
        [
            sprite("flame", pivot=[0.5, 0.2]),
            {"kind": "light", "color": ORANGE, "intensity": curve("fire_lamp"), "radius": 460},
        ],
        {"start_frame": chance(0, 40), "color": SOOT, **init},
        importance="important",
        shares=shares,
        stand_in=stand_in,
    )


SAMPLE = gathered(
    "Storm spark",
    ["lightning", "fire", "ice", "projectile", "impact", "combination"],
    LASTS,
    337,
    ([-630, -420, -230], [460, 390, 520]),
    [
        {"id": "place", "kind": "sustain", "start": 0, "duration": LASTS},
        {"id": "flight", "kind": "travel", "start": 0, "duration": HIT},
        {"id": "hit", "kind": "impact", "start": HIT, "duration": 0.4},
        {"id": "marks", "kind": "dissipation", "start": HIT + 0.04, "duration": 3.2},
    ],
    [
        # What the game has there: the creature, a fire and ice on the way.
        creature(HIDE, "place", LASTS),
        torch("place", LASTS, (330, 170, 300), 17, 1100),
        flames(
            "fire_on_the_way",
            "place",
            {"rate": 13},
            chance(0.6, 1),
            {
                "shape": {"kind": "disc", "radius": 22},
                "position": [FIRE_AT, 0, 6],
                "velocity": [cone(UP, 8, chance(20, 60))],
                "size": chance(100, 170),
            },
            [],
            stand_in=True,
        ),
        emitter(
            "ice_on_the_way",
            "place",
            {"count": 5},
            LASTS,
            {"kind": "mesh", "mesh": "ice_cluster", "material": "ice_cluster"},
            {
                "shape": {"kind": "box", "size": [30, 130, 0]},
                "position": [ICE_AT, 0, -4],
                "scale": chance(0.3, 0.62),
                "orientation": {"random": [[-8, -8, 0], [8, 8, 360]]},
                "color": ICE,
            },
            stand_in=True,
        ),
        # The spark.
        emitter(
            "spark",
            "flight",
            {"count": 1},
            HIT,
            [
                sprite("ball", sort="none"),
                {"kind": "light", "color": PALE, "intensity": curve("shiver"), "radius": 700},
            ],
            {"position": [START, 0, HEART], "velocity": [cone([-1, 0, 0], 0, FAST)], "size": 34, "color": [9, 10, 13]},
            importance="gameplay",
        ),
        emitter(
            "arcs",
            "flight",
            born("spark", "path", 95, 0.75),
            chance(0.05, 0.16),
            sprite("cling", sort="none"),
            {"size": chance(38, 105), "rotation": chance(0, 360), "opacity": chance(0.4, 1)},
            importance="important",
        ),
        emitter(
            "to_floor",
            "flight",
            born("spark", "path", 12),
            chance(0.08, 0.17),
            sprite("cling", facing="velocity", pivot=[0.5, 0.04], sort="none"),
            {"velocity": [cone([0, 0, -1], 40, 1)], "size": chance(105, 150), "opacity": chance(0.5, 1)},
            importance="important",
        ),
        burn("track", "flight", born("spark", "path", 5), chance(60, 130), 2.2, {"position": BELOW}),
        # What it carries of the fire, and of the ice.
        flames(
            "burning_tail",
            "flight",
            born("spark", "path", 62, 0.2),
            chance(0.24, 0.5),
            {"velocity": [cone([0.5, 0, 1], 25, chance(10, 60))], "size": chance(46, 110)},
            [FIRE],
        ),
        only(
            {
                **sparks("cinders", "flight", born("spark", "path", 60, 0.35), (30, 190), 80, {}),
                "importance": "cosmetic",
            },
            FIRE,
        ),
        emitter(
            "cold_tail",
            "flight",
            born("spark", "path", 30, 0.12),
            chance(0.7, 1.3),
            sprite("smoke"),
            {
                "velocity": [cone([0, 0, -1], 60, chance(8, 50))],
                "size": chance(36, 80),
                "rotation": chance(-180, 180),
                "color": COLD,
                "opacity": 0.5,
            },
            [do("scale_size", curve("roll"))],
            shares=[FROST],
        ),
        emitter(
            "splinters",
            "flight",
            born("spark", "path", 46, 0.55),
            chance(0.7, 1.3),
            {"kind": "mesh", "mesh": "splinter", "material": "ice_splinter"},
            {
                "shape": {"kind": "sphere", "radius": 9},
                "velocity": [outward(chance(10, 90))],
                "scale": chance(0.05, 0.16),
                "orientation": {"random": [[0, 0, 0], [360, 360, 360]]},
                "color": ICE,
            },
            [GRAVITY, do("spin", chance(-700, 700)), do("scale_size", curve("whole")), floor(0.3, 0.4, 2)],
            shares=[FROST],
        ),
        emitter(
            "frozen_track",
            "flight",
            born("spark", "path", 8),
            3,
            {"kind": "decal", "material": "frost", "depth": 16},
            {"position": BELOW, "size": chance(70, 130), "rotation": chance(0, 360)},
            shares=[FROST],
        ),
        # It hits.
        emitter(
            "flash_of_hit",
            "hit",
            {"count": 1},
            0.55,
            [
                sprite("flash", sort="none"),
                {"kind": "light", "color": PALE, "intensity": curve("hit_lamp"), "radius": 1100},
            ],
            {"position": [END + 14, 0, HEART], "size": 300, "color": [2.2, 2.6, 3.5]},
            [do("scale_opacity", curve("blink"))],
            importance="gameplay",
        ),
        burst("through", "hit", {"count": 12}, (110, 280), [0.6, 0, 0.3], 110, {"position": HERE}),
        burn("figure", "hit", {"count": 1}, 380, 2.8, {"position": [20, 0, 3]}),
        sparks("metal", "hit", {"count": 26}, (160, 720), 80, {"position": HERE}, [1, 0, 0.5]),
        emitter(
            "blaze",
            "hit",
            {"count": 3},
            chance(0.8, 1.15),
            [
                sprite("fireball"),
                {"kind": "light", "color": ORANGE, "intensity": curve("blaze_lamp"), "radius": 1100, "on_smoke": False},
            ],
            {
                "shape": {"kind": "sphere", "radius": 30},
                "position": [END + 10, 0, HEART + 12],
                "velocity": [cone([0.5, 0, 1], 60, chance(20, 90))],
                "size": chance(230, 330),
                "rotation": chance(-40, 40),
                "color": SOOT,
            },
            importance="gameplay",
            shares=[FIRE, LESS_FIRE],
        ),
        only(
            sparks("burning_drops", "hit", {"count": 60}, (220, 900), 75, {"position": HERE, "size": chance(1.6, 4)}),
            FIRE,
        ),
        emitter(
            "crown",
            "hit",
            {"count": 11},
            chance(2.6, 3.2),
            {"kind": "mesh", "mesh": "ice_cluster", "material": "ice_cluster"},
            {
                "shape": {"kind": "disc", "radius": 105, "inner_radius": 58},
                "position": [0, 0, -4],
                "scale": chance(0.22, 0.62),
                "orientation": {"random": [[-16, -16, 0], [16, 16, 360]]},
                "color": ICE,
            },
            [do("scale_size", curve("shot_up"))],
            importance="gameplay",
            shares=[FROST],
        ),
        emitter(
            "shards",
            "hit",
            {"count": 42},
            chance(1, 1.8),
            {"kind": "mesh", "mesh": "splinter", "material": "ice_splinter"},
            {
                "shape": {"kind": "sphere", "radius": 26},
                "position": HERE,
                "velocity": [outward(chance(120, 560)), cone(UP, 60, chance(40, 260))],
                "scale": chance(0.08, 0.4),
                "orientation": {"random": [[0, 0, 0], [360, 360, 360]]},
                "color": ICE,
            },
            [GRAVITY, do("spin", chance(-620, 620)), do("scale_size", curve("whole")), floor(0.28, 0.4, 3)],
            importance="important",
            shares=[FROST],
        ),
        emitter(
            "frozen_floor",
            "hit",
            {"count": 1},
            3.4,
            {"kind": "decal", "material": "frost", "depth": 20},
            {"position": [0, 0, 2], "size": 430, "rotation": chance(0, 360)},
            [do("scale_size", curve("shot_up"))],
            shares=[FROST],
        ),
        # Fire on ice.
        emitter(
            "steam",
            "hit",
            {"count": 15},
            chance(1.7, 2.8),
            sprite("smoke"),
            {
                "shape": {"kind": "sphere", "radius": 45},
                "position": [END, 0, HEART - 12],
                "velocity": [outward(chance(120, 460)), cone(UP, 30, chance(20, 150))],
                "size": chance(130, 240),
                "rotation": chance(-180, 180),
                "color": STEAM,
                "opacity": 0.8,
            },
            [do("drag", 3), do("spin", chance(-24, 24)), do("scale_size", curve("roll"))],
            importance="important",
            shares=[FIRE, FROST],
        ),
        emitter(
            "storm_in_steam",
            "hit",
            {"rate": 34},
            chance(0.06, 0.2),
            [
                sprite("cling", sort="none"),
                {"kind": "light", "color": PALE, "intensity": curve("shiver"), "radius": 420},
            ],
            {
                "shape": {"kind": "sphere", "radius": 130},
                "position": [END + 20, 0, HEART + 20],
                "size": chance(90, 230),
                "rotation": chance(0, 360),
                "opacity": chance(0.4, 1),
            },
            importance="important",
            shares=[FIRE, FROST],
        ),
        # What stays on the creature.
        *[
            emitter(
                name,
                "marks",
                {"count": 1},
                life,
                {"kind": "mesh", "mesh": BODY, "material": name},
                {"color": color},
                space="local",
                importance="gameplay",
                shares=shares,
            )
            for name, life, color, shares in (
                ("char", 3.6, [0.011, 0.0095, 0.0085], [FIRE]),
                ("rime", 3.6, [1, 1, 1], [FROST]),
                ("current", 2.2, [1, 1, 1], None),
            )
        ],
        flames(
            "licks",
            "marks",
            {"rate": 34, "duration": 2.4},
            chance(0.4, 0.8),
            {
                "shape": SURFACE,
                "velocity": [outward(chance(2, 14)), cone(UP, 12, chance(20, 70))],
                "size": chance(46, 110),
            },
            [FIRE, LESS_FIRE],
        ),
        emitter(
            "boiling_off",
            "marks",
            {"rate": 16, "duration": 2.6},
            chance(0.9, 1.6),
            sprite("smoke"),
            {
                "shape": SURFACE,
                "velocity": [outward(chance(8, 40)), cone(UP, 16, chance(50, 130))],
                "size": chance(36, 80),
                "rotation": chance(-180, 180),
                "color": STEAM,
                "opacity": 0.6,
            },
            [do("scale_size", curve("roll"))],
            shares=[FIRE, FROST],
        ),
        emitter(
            "leaps",
            "marks",
            {"rate": 17, "duration": 2},
            chance(0.06, 0.18),
            sprite("cling", facing="velocity", sort="none"),
            {
                "shape": SURFACE,
                "velocity": [outward(0.6), cone(UP, 60, 1)],
                "size": chance(30, 95),
                "opacity": chance(0.35, 1),
            },
            importance="important",
        ),
    ],
    {
        **lightning.CURVES,
        "met_fire": linear([0, 0], [passes(FIRE_AT + 12), 0], [passes(FIRE_AT - 12), 1], [1, 1]),
        "met_ice": linear([0, 0], [passes(ICE_AT + 12), 0], [passes(ICE_AT - 12), 1], [1, 1]),
        "shiver": linear([0, 1.4], [0.13, 3.4], [0.2, 1.3], [0.41, 3.8], [0.5, 1.6], [0.72, 3.6], [0.8, 1.7], [1, 3]),
        "fire_lamp": smooth([0, 0], [0.3, 0.55], [1, 0]),
        "blaze_lamp": smooth([0, 14], [0.12, 8], [0.4, 2.6], [1, 0]),
        "hit_lamp": linear([0, 26], [0.1, 7], [0.26, 1.6], [0.34, 6], [0.5, 1], [0.7, 2.5], [1, 0]),
        "blink": linear([0, 1], [0.12, 0.4], [0.2, 0], [1, 0]),
        "burning": smooth([0, 0], [0.15, 1], [0.6, 0.8], [1, 0]),
        "dying": smooth([0, 0], [0.5, 0.12], [1, 0.95]),
        "thick": smooth([0, 1.2], [0.35, 1], [0.7, 0.45], [1, 0]),
        "spent": smooth([0, 0], [0.2, 0.08], [0.45, 0.38], [0.75, 0.85], [1, 1]),
        "shot_up": smooth([0, 0.05], [0.03, 0.8], [0.06, 1.05], [0.09, 1], [0.86, 1], [1, 0]),
        "frosted": smooth([0, 0], [0.06, 0.85], [0.7, 0.7], [1, 0]),
        "marked": smooth([0, 0], [0.14, 0.74], [0.7, 0.74], [1, 0]),
        "iced_over": smooth([0, 0], [0.22, 0.66], [0.75, 0.66], [1, 0]),
        "running_out": linear([0, 1.2], [0.2, 0.9], [0.45, 0.35], [0.75, 0.12], [1, 0]),
    },
    {
        **lightning.MATERIALS,
        BODY: carved_material(BODY),
        "ball": glow(5, 10),
        "flame": book_material("lick", curve("burning"), fire=16, cooled=curve("dying"), soft=10),
        "fireball": book_material("fireball", curve("thick"), fire=34, cooled=curve("spent"), pace=0.62, soft=50),
        "ice_splinter": carved_material("splinter", rim=[0.09, 0.125, 0.15], inside=0.12, shine=1.4),
        "ice_cluster": carved_material("ice_cluster", rim=[0.09, 0.125, 0.15], inside=0.12, shine=1.4),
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
        "char": charred(curve("marked"), TALL, 0),
        "rime": iced(curve("iced_over"), 0, TALL),
        "current": electric(curve("running_out")),
    },
    group="Lightning",
    parameters={
        "fire": number(0, 0, 1, "How much fire the spark has taken up.", "met_fire"),
        "ice": number(0, 0, 1, "How much ice the spark has taken up.", "met_ice"),
    },
)
