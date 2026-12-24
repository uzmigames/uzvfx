"""What the states of a creature share: the body that carries them, and what covers it.

A state lives on a body: something covers the skin, something comes out of the surface, and the ground below takes part.
The game moves `amount` from 0 to 1 when the state begins, and back when it ends; the preview does it once in each turn
of the loop. The body is only a stand-in: in the game it is the creature that carries the effect.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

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
    gathered,
    glow,
    number,
    outward,
    parameter,
    share,
    smooth,
    sprite,
    use,
)

BODY = "ghoul"
TALL = 190.0
TURN = 8.0  # seconds of the loop: it begins, holds and ends
UP = [0, 0, 1]
GRAVITY = do("acceleration", [0, 0, -980])
HIDE = [0.2, 0.175, 0.15]
SURFACE = {"kind": "surface", "mesh": BODY}
AMOUNT = parameter("amount")

CURVES: Json = {
    "comes_and_goes": smooth([0, 0], [0.02, 0], [0.2, 1], [0.8, 1], [0.95, 0], [1, 0]),
    "thin": smooth([0, 0], [0.2, 0.75], [0.5, 0.5], [1, 0]),
    "roll": smooth([0, 0.5], [0.3, 1], [1, 1.7]),
    "whole": smooth([0, 1], [0.8, 1], [1, 0]),
    "cooling": smooth([0, 1, 1, 1], [0.4, 1, 0.5, 0.22], [1, 0.22, 0.03, 0.01]),
    "swell": smooth([0, 0], [0.3, 1], [0.7, 1], [1, 0]),
}
MATERIALS: Json = {
    BODY: carved_material(BODY),
    "smoke": book_material("puff", curve("thin"), pace=0.62, soft=30),
    "spark": glow(1.4, 4),
}


def covered(*layers: Json, blend: str = "cover", lit: bool = True) -> Json:
    """A material that lies on the skin. Only its front is seen, so nothing of the far side shows through."""
    light = {"lighting": "lit"} if lit else {}
    return {"blend": blend, **light, "two_sided": False, "layers": list(layers)}


def wrapped(size: float, tall: float = 1, texture: str = "hide") -> Json:
    return use("wrap", map={"texture": texture}, size=size, tall=tall, run=0)


def charred(amount: Any = AMOUNT, begin: float = 0, end: float = TALL) -> Json:
    """Skin that burns black behind a glowing front."""
    return covered(
        wrapped(70),
        use("relief", channels=[0, 0, 0.7, 0.3], height=0.5),
        use("spread", amount=amount, **{"from": begin, "to": end}, rough=0.62, wide=0.16),
        use("smoulder", gradient={"texture": "ramp_burn"}, intensity=9, cracks=0.6, pace=0.5),
        use("opacity", value=0.94),
    )


def iced(amount: Any = AMOUNT, begin: float = 0, end: float = TALL) -> Json:
    """Ice that closes over the skin behind a white front."""
    return covered(
        wrapped(27),
        use("relief", channels=[0.2, 0, 0.5, 0.3], height=0.45),
        use("spread", amount=amount, **{"from": begin, "to": end}, rough=0.4, wide=0.22),
        use("rime", clear=[0.085, 0.13, 0.165], milk=[0.62, 0.74, 0.82], least=0.6),
    )


def electric(amount: Any = AMOUNT) -> Json:
    """Lightning that runs over the skin."""
    return covered(
        use("crawl", map={"texture": "hide"}, size=90, rate=12, width=0.28),
        use("filament", core=[13, 14.5, 18], halo=[0.46, 0.58, 0.85]),
        use("opacity", value=amount),
        blend="additive",
        lit=False,
    )


def creature(color: Sequence[float] = HIDE, phase: str = "held", life: float = TURN) -> Json:
    look = {"kind": "mesh", "mesh": BODY, "material": BODY}
    return emitter("creature", phase, {"count": 1}, life, look, {"color": list(color)}, space="local", stand_in=True)


def torch(
    phase: str = "held",
    life: float = TURN,
    at: Sequence[float] = (170, 70, 215),
    bright: float = 3.4,
    far: float = 520,
    color: Sequence[float] = (1, 0.74, 0.5),
) -> Json:
    """A light of the place, so that the creature can be seen where the state gives none."""
    light = {"kind": "light", "color": list(color), "intensity": bright, "radius": far}
    return emitter("torch", phase, {"count": 1}, life, light, {"position": list(at)}, stand_in=True)


def moon(phase: str = "held", life: float = TURN) -> Json:
    """A cold light from behind, which draws the outline of the creature and what shines on it."""
    light = {"kind": "light", "color": [0.62, 0.76, 1], "intensity": 5, "radius": 620}
    return emitter("moon", phase, {"count": 1}, life, light, {"position": [-190, -150, 250]}, stand_in=True)


def cover(material: str, color: Sequence[float] = (1, 1, 1), name: str = "", life: float = TURN) -> Json:
    look = {"kind": "mesh", "mesh": BODY, "material": material}
    init = {"color": list(color)}
    return emitter(name or material, "held", {"count": 1}, life, look, init, space="local", importance="gameplay")


def given_off(
    name: str,
    spawn: Json,
    life: Any,
    render: Json | list[Json],
    init: Json,
    simulate: list[Json] | None = None,
    importance: str = "important",
    space: str = "world",
) -> Json:
    """Particles that come out of the skin, as many as `amount` says."""
    init = {"shape": SURFACE, **init}
    return emitter(name, "held", spawn, life, render, init, simulate, space, importance, [share("amount")])


def while_held(what: Json) -> Json:
    """The same emitter, with as many births as `amount` says."""
    return {**what, "share": [share("amount")]}


def breath(name: str, rate: float, size: tuple[float, float], color: Sequence[float], init: Json) -> Json:
    """Smoke or vapour that leaves the skin."""
    look = {
        "velocity": [outward(chance(4, 18)), cone([0.1, 0, 1], 18, chance(30, 80))],
        "size": chance(*size),
        "rotation": chance(-180, 180),
        "color": list(color),
        **init,
    }
    simulate = [do("scale_size", curve("roll")), do("spin", chance(-25, 25))]
    return given_off(name, {"rate": rate}, chance(1, 1.8), sprite("smoke"), look, simulate, "cosmetic")


def state(
    name: str,
    tags: list[str],
    seed: int,
    bounds: tuple[Sequence[float], Sequence[float]],
    emitters: list[Json],
    curves: Json,
    materials: Json,
    *,
    category: str = "Spells",
    group: str = "",
    phases: list[Json] | None = None,
    lamp: Json | None = None,
) -> Sample:
    held = {"id": "held", "kind": "sustain", "start": 0, "duration": TURN}
    return gathered(
        name,
        ["status", "creature", "loop", *tags],
        TURN,
        seed,
        bounds,
        [held, *(phases or [])],
        [creature(), lamp or torch(), moon(), *emitters],
        {**CURVES, **curves},
        {**MATERIALS, **materials},
        category=category,
        group=group,
        loop=True,
        parameters={"amount": number(1, 0, 1, "How far the state has come over the creature.", "comes_and_goes")},
    )
