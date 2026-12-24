"""Two cuts of a heavy blade, there and back: the way of the steel, its bright tip, air that bends, sparks and dust."""

from library.kit import (
    Json,
    Sample,
    book_material,
    chance,
    cone,
    curve,
    do,
    emitter,
    glow,
    linear,
    outward,
    read,
    smooth,
    sprite,
    use,
)

SECOND = 0.26  # seconds until the blade comes back
TIP = {"kind": "disc", "radius": 235, "inner_radius": 170, "arc": 150}


def cut(name: str, turn: list[float], size: float) -> list[Json]:
    """One blow. `turn` is that of the plane of the blade; upside down it goes the other way."""

    ahead = 1 if turn[0] < 90 else -1

    def way(part: str, scale: float, color: list[float], importance: str = "important") -> Json:
        return emitter(
            f"{name}_{part}",
            name,
            {"count": 1},
            0.36,  # the same for all parts, or their heads are not at the same place
            {"kind": "mesh", "mesh": "crescent", "material": part},
            {"position": [0, 0, 115], "scale": scale * size, "orientation": turn, "color": color},
            [do("scale_size", curve("grow"))],
            importance=importance,
        )

    return [
        way("air", 2.6, [1, 1, 1], "cosmetic"),
        way("wind", 2.62, [0.3, 0.32, 0.35], "cosmetic"),
        way("steel", 2.4, [1, 1, 1], "gameplay"),
        way("edge", 2.42, [1.1, 1.06, 1]),
        emitter(
            f"{name}_sparks",
            name,
            {"count": chance(22, 30)},
            chance(0.16, 0.42),
            sprite("spark", facing="velocity", stretch=0.03, sort="none"),
            {
                "shape": TIP,
                "position": [0, 0, 115],
                "velocity": [
                    outward(chance(120, 620)),
                    cone([0, ahead, 0.1], 24, chance(180, 720)),
                ],
                "size": chance(1.4, 3),
                "color": [16, 8, 2.6],
            },
            [do("acceleration", [0, 0, -500]), do("drag", 3), do("scale_color", curve("cooling"))],
        ),
        emitter(
            f"{name}_light",
            name,
            {"count": 1},
            0.16,
            {"kind": "light", "color": [1, 0.9, 0.78], "intensity": curve("lamp"), "radius": 520},
            {"position": [130, 0, 125]},
        ),
    ]


SAMPLE = Sample(
    "Sword slash",
    "Attacks",
    ["melee", "blade", "metal", "combo"],
    {
        "duration": 1.3,
        "loop": False,
        "seed": 131,
        "bounds": {"min": [-330, -550, -240], "max": [520, 420, 450]},
        "curves": {
            "grow": smooth([0, 0.93], [0.3, 1], [1, 1.05]),
            "head": smooth([0, 0], [0.12, 0.42], [0.3, 1.06], [1, 1.2]),
            "tail": smooth([0, 0.5], [0.3, 0.95], [0.6, 1.3], [1, 1.5]),
            "worn": smooth([0, 0.05], [0.3, 0.12], [0.65, 0.5], [1, 1.25]),
            "blown": smooth([0, 0.2], [0.3, 0.3], [1, 1.1]),
            "hot": linear([0, 0.7], [0.3, 0.5], [0.6, 0.2], [1, 0.06]),
            "gone": smooth([0, 1], [0.32, 1], [0.6, 0], [1, 0]),
            "cooling": smooth([0, 1, 1, 1], [0.5, 1, 0.62, 0.28], [1, 0.2, 0.04, 0.01]),
            "lamp": linear([0, 1], [0.35, 3], [1, 0]),
            "puff": smooth([0, 0], [0.2, 0.34], [1, 0]),
            "roll": smooth([0, 0.5], [0.3, 1], [1, 1.5]),
        },
        "phases": [
            {"id": "first", "kind": "impact", "start": 0, "duration": 0.42},
            {"id": "second", "kind": "impact", "start": SECOND, "duration": 0.42},
        ],
        "emitters": [
            *cut("first", [14, -8, -12], 1),
            *cut("second", [162, 6, 10], 1.12),
            emitter(
                "dust",
                "second",
                {"count": 12},
                chance(0.5, 0.95),
                sprite("dust"),
                {
                    "shape": {"kind": "disc", "radius": 200, "inner_radius": 120, "arc": 170},
                    "position": [0, 0, 34],
                    "velocity": [outward(chance(160, 520)), cone([0, -1, 0.15], 20, chance(60, 260))],
                    "size": chance(150, 260),
                    "rotation": chance(-180, 180),
                    "color": [0.34, 0.3, 0.26],
                },
                [do("drag", 3.4), do("spin", chance(-40, 40)), do("scale_size", curve("roll"))],
            ),
        ],
        "materials": {
            "steel": {
                "blend": "cover",
                "layers": [
                    use("scroll", tile=[0.55, 2.2], speed=[-1.5, 0]),
                    read("smoke", "edge"),
                    use("sweep", head=curve("head"), tail=curve("tail"), thin=1.5),
                    use("erosion", threshold=curve("worn"), softness=0.4),
                    use("ramp", gradient={"texture": "ramp_steel"}, intensity=curve("hot"), offset=0.12),
                    use("coverage", value=0.45),
                ],
            },
            "edge": {
                "blend": "additive",
                "layers": [
                    use("sweep", head=curve("head"), tail=0.55, thin=14),
                    use("opacity", value=curve("gone")),
                    use("soft_depth", distance=10),
                ],
            },
            "wind": {
                "blend": "additive",
                "layers": [
                    use("scroll", tile=[0.4, 4.5], speed=[-0.9, 0]),
                    read("smoke", "noise"),
                    use("sweep", head=curve("head"), tail=curve("tail"), thin=0.8),
                    use("erosion", threshold=curve("blown"), softness=0.3),
                    use("opacity", value=0.3),
                    use("soft_depth", distance=20),
                ],
            },
            "air": {
                "blend": "distort",
                "layers": [
                    use("scroll", tile=[0.6, 1.4], speed=[-1, 0]),
                    read("flow", "distort_x"),
                    use("sweep", head=curve("head"), tail=0.8, thin=1),
                    use("opacity", value=curve("gone")),
                    use("refraction", strength=9),
                ],
            },
            "spark": glow(1.0, 3),
            "dust": book_material("puff", curve("puff"), pace=0.62, soft=40),
        },
        "tiers": {
            "low": {"spawn_scale": 0.5, "disable": ["dust", "first_wind", "second_wind"]},
            "medium": {"spawn_scale": 0.8},
        },
    },
    importance="gameplay",
)
