"""Lightning that is held and then let go: a spear of it strikes and stays, the ground around it discharges towards the
middle, a breath of silence, and the great bolt that breaks the stone and leaves it glowing."""

from library.kit import (
    Json,
    Sample,
    bolt_material,
    book_material,
    carved_material,
    chance,
    coals_material,
    cone,
    cracks_material,
    curve,
    do,
    drawn_material,
    emitter,
    floor,
    glow,
    linear,
    noise,
    outward,
    smooth,
    soot_material,
    sprite,
    use,
)

UP = [0, 0, 1]
SLANT = [cone([0.34, -0.14, 1], 0, 1)]  # a sprite that faces its velocity stands along it, and only turns around it
GRAVITY = do("acceleration", [0, 0, -980])
SPEAR, HIT = 0.25, 1.75  # seconds until the spear and until the great bolt
PALE, AMBER = [0.56, 0.72, 1], [30, 10, 2]
CORE, HALO = [15, 17, 22], [0.75, 0.98, 1.5]
SMOKE, DUST = [0.17, 0.16, 0.155], [0.33, 0.29, 0.25]


def lamp(
    name: str, phase: str, life: float, bright: str, high: float, radius: float, color: list[float] = PALE
) -> Json:
    return emitter(
        name,
        phase,
        {"count": 1},
        life,
        {"kind": "light", "color": color, "intensity": curve(bright), "radius": radius},
        {"position": [0, 0, high]},
        importance="important",
    )


def strands(
    name: str, phase: str, count: int, life: object, width: object, height: float, material: str = "bolt"
) -> Json:
    """Bolts from one place in the sky to one on the ground."""
    return emitter(
        name,
        phase,
        {"count": count},
        life,
        sprite(material, facing="velocity", pivot=[0.5, 0], sort="none"),
        {"velocity": SLANT, "size": {"width": width, "height": height}},
        importance="gameplay",
    )


def crawling(name: str, phase: str, spawn: Json, radius: float, inner: float, speed: object, life: object) -> Json:
    """Short discharges over the ground."""
    return emitter(
        name,
        phase,
        spawn,
        life,
        sprite("arc", facing="ground", sort="none"),
        {
            "shape": {"kind": "disc", "radius": radius, "inner_radius": inner},
            "position": [0, 0, 7],
            "velocity": [outward(speed)],
            "size": {"width": chance(45, 105), "height": chance(110, 250)},
            "rotation": chance(0, 360),
            "opacity": chance(0.35, 1),
        },
        importance="important",
    )


def stones(name: str, mesh: str, count: Json, scale: Json, up: Json, out: Json) -> Json:
    return emitter(
        name,
        "strike",
        {"count": count},
        chance(1.3, 2.2),
        {"kind": "mesh", "mesh": mesh, "material": mesh},
        {
            "shape": {"kind": "disc", "radius": 110, "inner_radius": 20},
            "position": [0, 0, 20],
            "velocity": [outward(out), cone(UP, 24, up)],
            "scale": scale,
            "orientation": {"random": [[0, 0, 0], [360, 360, 360]]},
            "color": [0.13, 0.115, 0.1],
        },
        [GRAVITY, do("spin", chance(-520, 520)), do("scale_size", curve("whole")), floor(0.28, 0.5, 9)],
        importance="important",
    )


SAMPLE = Sample(
    "Storm judgement",
    "Spells",
    ["lightning", "area", "impact", "crater"],
    {
        "duration": 5,
        "loop": False,
        "seed": 131,
        "bounds": {"min": [-1260, -1260, -1230], "max": [1260, 1260, 2000]},
        "curves": {
            "held": linear([0, 1.5], [0.06, 1.1], [0.12, 0.5], [0.8, 0.62], [0.95, 0.9], [1, 0]),
            "flicker": linear([0, 1.6], [0.3, 1.2], [0.38, 0.2], [0.5, 1.3], [0.64, 0.15], [0.74, 0.7], [1, 0]),
            "snap": linear([0, 1], [0.3, 0.7], [1, 0]),
            "first_lamp": linear([0, 150], [0.05, 60], [0.12, 9], [0.7, 14], [0.95, 26], [1, 0]),
            "lamp": linear([0, 620], [0.05, 380], [0.09, 60], [0.13, 220], [0.2, 40], [0.45, 10], [1, 0]),
            "embers": smooth([0, 0], [0.1, 9], [0.4, 4], [1, 0]),
            "drawn_in": smooth([0, 0], [0.4, 0.7], [0.9, 1], [1, 0]),
            "front": smooth([0, 0.4], [0.2, 0.62], [0.5, 0.4], [1, 0]),
            "roll": smooth([0, 0.5], [0.25, 1], [1, 1.6]),
            "thin": smooth([0, 0.95], [0.3, 0.6], [1, 0]),
            "thick": smooth([0, 1.3], [0.35, 0.9], [0.7, 0.4], [1, 0]),
            "spent": smooth([0, 0], [0.3, 0.12], [0.6, 0.6], [1, 1]),
            "rise": smooth([0, 0.35], [0.03, 1.05], [0.06, 1], [0.86, 1], [1, 0.03]),
            "cold": smooth([0, 0.08], [0.2, 0.26], [0.65, 0.52], [1, 1.25]),
            "run": smooth([0, 9], [0.03, 0.8], [0.08, 0.15], [1, 0.1]),
            "burnt": smooth([0, 0], [0.03, 0.9], [0.75, 0.85], [1, 0]),
            "scorched": smooth([0, 0.02], [0.75, 0.05], [1, 1.2]),
            "burning": smooth([0, 0], [0.12, 1], [0.6, 0.7], [1, 0]),
            "dying": smooth([0, 0], [0.4, 0.15], [1, 0.95]),
            "cooling": smooth([0, 1, 1, 1], [0.4, 1, 0.5, 0.22], [1, 0.22, 0.03, 0.01]),
            "whole": smooth([0, 1], [0.8, 1], [1, 0]),
        },
        "phases": [
            {"id": "omen", "kind": "anticipation", "start": 0, "duration": SPEAR},
            {"id": "pierce", "kind": "cast", "start": SPEAR, "duration": 0.4},
            {"id": "hold", "kind": "anticipation", "start": SPEAR, "duration": HIT - SPEAR},
            {"id": "strike", "kind": "impact", "start": HIT, "duration": 0.4},
            {"id": "again", "kind": "impact", "start": HIT + 0.12, "duration": 0.3},
            {"id": "settle", "kind": "dissipation", "start": HIT + 0.05, "duration": 3},
        ],
        "emitters": [
            # The spear, which stays.
            emitter(
                "omen",
                "omen",
                {"rate": 60},
                chance(0.1, 0.24),
                sprite("spark", facing="velocity", stretch=0.05, sort="none"),
                {
                    "shape": {"kind": "sphere", "radius": 170},
                    "position": [0, 0, 60],
                    "velocity": [outward(chance(-700, -300))],
                    "size": chance(1.2, 2.6),
                    "color": [9, 12, 18],
                },
            ),
            strands("spear", "hold", 3, HIT - SPEAR - 0.1, chance(90, 210), 760, "spear"),
            emitter(
                "tip",
                "hold",
                {"count": 1},
                HIT - SPEAR - 0.1,
                sprite("tip", sort="none"),
                {"position": [0, 0, 22], "size": 190, "color": [3.2, 4.2, 6.4]},
                [do("scale_opacity", curve("held"))],
                importance="important",
            ),
            lamp("held_lamp", "hold", HIT - SPEAR - 0.1, "first_lamp", 110, 1100),
            crawling("bite", "pierce", {"count": 16}, 90, 30, chance(500, 1500), chance(0.1, 0.24)),
            emitter(
                "shiver",
                "pierce",
                {"count": 9},
                chance(0.8, 1.3),
                sprite("dust"),
                {
                    "shape": {"kind": "disc", "radius": 60, "inner_radius": 40},
                    "position": [0, 0, 34],
                    "velocity": [outward(chance(420, 950))],
                    "size": chance(130, 230),
                    "rotation": chance(-180, 180),
                    "color": DUST,
                },
                [do("drag", 4), do("scale_size", curve("roll"))],
            ),
            # The ground discharges towards it.
            crawling("closing", "hold", {"count": 34}, 520, 440, -330, 1.25),
            crawling("sting", "hold", {"rate": 26}, 420, 60, 0, chance(0.05, 0.13)),
            emitter(
                "drawn",
                "hold",
                {"count": 1},
                HIT - SPEAR,
                sprite("drawn", facing="ground", sort="none"),
                {"position": [0, 0, 5], "size": 1150, "color": DUST},
            ),
            emitter(
                "grit",
                "hold",
                {"rate": 60, "duration": 1.2},
                chance(0.4, 0.8),
                sprite("spark", facing="velocity", stretch=0.03, sort="none"),
                {
                    "shape": {"kind": "disc", "radius": 430, "inner_radius": 90},
                    "position": [0, 0, 6],
                    "velocity": [outward(chance(-420, -120)), cone(UP, 12, chance(30, 180))],
                    "size": chance(1.1, 2.6),
                    "color": [8, 10, 15],
                },
                [noise(500, 0.01), do("scale_opacity", curve("whole"))],
            ),
            # The great bolt.
            strands("bolt", "strike", 3, chance(0.26, 0.4), chance(330, 620), 1750),
            strands("second", "again", 2, chance(0.16, 0.28), chance(240, 420), 1650),
            emitter(
                "flash",
                "strike",
                {"count": 1},
                0.1,
                [sprite("flash", facing="ground", sort="none"), sprite("halo", sort="none")],
                {"position": [0, 0, 20], "size": 1700, "color": [3.4, 4.2, 6]},
                [do("scale_opacity", curve("snap"))],
                importance="important",
            ),
            lamp("lamp", "strike", 1.2, "lamp", 260, 2300),
            crawling("crown", "strike", {"count": 20}, 170, 60, chance(500, 1700), chance(0.12, 0.34)),
            emitter(
                "body",
                "strike",
                {"count": 1},
                1.1,
                sprite("body", pivot=[0.5, 0.06], sort="none"),
                {"size": 820, "color": SMOKE},
                importance="important",
            ),
            emitter(
                "wave",
                "strike",
                {"count": 1},
                0.95,
                [sprite("push", facing="ground", sort="none"), sprite("wave", facing="ground", sort="none")],
                {"position": [0, 0, 12], "size": 1700, "rotation": chance(0, 360), "color": DUST},
                importance="important",
            ),
            emitter(
                "dust",
                "settle",
                {"count": 17},
                chance(1.1, 2.1),
                sprite("dust"),
                {
                    "shape": {"kind": "disc", "radius": 140, "inner_radius": 90},
                    "position": [0, 0, 55],
                    "velocity": [outward(chance(600, 1600)), cone(UP, 30, chance(0, 260))],
                    "size": chance(230, 400),
                    "rotation": chance(-180, 180),
                    "color": DUST,
                },
                [do("drag", 4), do("spin", chance(-40, 40)), do("scale_size", curve("roll"))],
            ),
            stones("slabs", "slab", chance(7, 10), chance(0.2, 0.6), chance(420, 900), chance(120, 420)),
            stones("rubble", "boulder", chance(14, 18), chance(0.07, 0.24), chance(420, 1150), chance(100, 620)),
            emitter(
                "sparks",
                "strike",
                {"count": chance(56, 72)},
                chance(0.5, 1.4),
                sprite("spark", facing="velocity", stretch=0.04, sort="none"),
                {
                    "position": [0, 0, 20],
                    "velocity": [cone(UP, 76, chance(400, 1700))],
                    "size": chance(1.4, 3.6),
                    "color": AMBER,
                },
                [GRAVITY, do("drag", 1.1), do("scale_color", curve("cooling")), floor(0.42, 0.3, 1)],
            ),
            # What it leaves.
            emitter(
                "soot",
                "strike",
                {"count": 1},
                3.2,
                {"kind": "decal", "material": "soot", "depth": 30},
                {"size": 950, "rotation": 20, "color": [0.007, 0.006, 0.0055]},
            ),
            emitter(
                "mark",
                "strike",
                {"count": 1},
                3.2,
                {"kind": "decal", "material": "mark", "depth": 30},
                {"size": 1250, "rotation": 20, "color": [0.006, 0.0055, 0.005]},
            ),
            emitter(
                "coals",
                "strike",
                {"count": 1},
                3,
                sprite("coals", facing="ground", sort="none"),
                {"position": [0, 0, 5], "size": 400, "rotation": 70},
                importance="important",
            ),
            emitter(
                "crater",
                "strike",
                {"count": 1},
                3.2,
                {"kind": "mesh", "mesh": "crater", "material": "crater"},
                {"position": [0, 0, -34], "scale": 1.05, "orientation": [0, 0, 120], "color": [0.05, 0.043, 0.038]},
                [do("scale_size", curve("rise"))],
                importance="important",
            ),
            emitter(
                "fires",
                "settle",
                {"rate": 8, "duration": 1.6},
                chance(0.7, 1.2),
                sprite("fire", pivot=[0.5, 0.08]),
                {
                    "shape": {"kind": "disc", "radius": 120},
                    "position": [0, 0, 4],
                    "size": chance(60, 150),
                    "start_frame": chance(0, 16),
                    "color": SMOKE,
                },
            ),
            emitter(
                "smoke",
                "settle",
                {"rate": 8, "duration": 1.6},
                chance(1.3, 2.1),
                sprite("smoke"),
                {
                    "shape": {"kind": "disc", "radius": 90},
                    "position": [0, 0, 70],
                    "velocity": [cone([0.12, 0, 1], 14, chance(110, 230))],
                    "size": chance(170, 300),
                    "rotation": chance(-180, 180),
                    "color": SMOKE,
                },
                [do("drag", 0.6), do("spin", chance(-20, 20)), do("scale_size", curve("roll"))],
            ),
            crawling("leftover", "settle", {"rate": 20, "duration": 1.6}, 330, 60, 0, chance(0.05, 0.14)),
            lamp("embers", "settle", 2.9, "embers", 70, 560, [1, 0.34, 0.09]),
        ],
        "materials": {
            "bolt": bolt_material(CORE, HALO, curve("flicker"), rate=30),
            "spear": bolt_material(CORE, HALO, curve("held"), rate=20),
            "arc": bolt_material([4.6, 5.4, 7.4], [0.21, 0.28, 0.42], curve("whole"), rate=26),
            "tip": glow(3.4, 30),
            "drawn": drawn_material(curve("drawn_in")),
            "push": {
                "blend": "distort",
                "layers": [use("opacity", value=curve("snap")), use("pull", strength=-30, hole=0)],
            },
            "body": book_material("blast", curve("thick"), fire=24, cooled=curve("spent"), pace=0.6, soft=80),
            "wave": book_material("shock", curve("front"), pace=0.62, relief=1.8, shade=0.4, soft=12),
            "dust": book_material("puff", curve("thin"), pace=0.62, soft=50),
            "smoke": book_material("puff", curve("thin"), pace=0.62, soft=50),
            "fire": book_material("campfire", curve("burning"), fire=18, cooled=curve("dying"), soft=16),
            "mark": cracks_material(curve("run"), curve("burnt")),
            "soot": soot_material(curve("scorched"), curve("burnt")),
            "crater": carved_material("crater"),
            "coals": coals_material(curve("cold"), 7),
            "slab": carved_material("slab"),
            "boulder": carved_material("boulder"),
            "spark": glow(1.4, 4),
            "flash": glow(2.6, 1),
            "halo": glow(4, 200),
        },
        "tiers": {
            "low": {"spawn_scale": 0.45, "disable": ["omen", "grit", "sting", "leftover", "smoke"]},
            "medium": {"spawn_scale": 0.7},
        },
    },
    importance="gameplay",
    group="Lightning",
)
