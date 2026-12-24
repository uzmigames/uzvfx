# ruff: noqa: E501
"""What the pieces are, and the words for their pictures.

One substance each. The colour belongs to the effect, so the same stone can be basalt, lava or ice.
"""

from __future__ import annotations

from typing import NamedTuple


class Piece(NamedTuple):
    metres: float  # of the longest side
    triangles: int  # of the mesh in the effect
    pixels: int  # of the side of its relief
    stands: bool  # its foot is the origin; otherwise the middle, with the thin end along +X
    aspect: str  # of the photograph
    what: str
    alive: bool = False  # a body and no thing: `BODY` are the words for its picture


HEAD = """Use case: source photograph for a photogrammetry-grade image-to-3D reconstruction.
A museum-archive photograph of ONE REAL, FULL-SIZE natural object, set alone on a plain light grey background.

OBJECT: {what}

REALISM RULES (most important):
- as it is found in nature: true fracture, true growth, true weight; large clear forms first, then dense fine relief at every scale down to the millimetre;
- asymmetric, no two parts equal; sharp where it broke, worn where it lay in the open;
- one substance, matt and dry, evenly lit, so that every hollow and every edge can be read.
FORBIDDEN: stylised, cartoon, toy, miniature, clay or game-asset look; glow, fire, smoke, magic, particles; transparency and mirror reflections; decoration; smooth plastic surfaces; cracks drawn as neat lines; perfect symmetry; text.

VIEW: 85 mm lens or longer, camera slightly above, about 15 degrees down, the object turned slightly so that its front and one side are visible. It is complete, fills the frame as much as it can and keeps clear of every border: at least a twentieth of the picture stays free on each side. ONE connected body, nothing loose, nothing floating, no ground, no stand. Large soft light from the upper left, open shadows, no cast shadow on the background, everything in focus."""

# What a preview puts where the game has a creature.
BODY = """Use case: source photograph for a photogrammetry-grade image-to-3D reconstruction.
A museum-archive photograph of ONE REAL, FULL-SIZE figure made for a dark, realistic horror film, set alone on a plain light grey background.

FIGURE: {what}

REALISM RULES (most important):
- true anatomy: bones, sinews and muscles where they belong, true weight on both feet; large clear forms first, then dense fine relief of the skin at every scale;
- not quite symmetric, worn and scarred;
- matt and dry, evenly lit, so that every hollow and every edge can be read.
FORBIDDEN: stylised, cartoon, toy, miniature, clay or game-asset look; glow, fire, smoke, magic, particles; blood; gloss; weapons, armour, hair that floats, loose hanging pieces; text.

VIEW: 85 mm lens or longer, camera at the height of the chest, straight from the front, the whole figure from head to feet. It fills the frame as much as it can and keeps clear of every border: at least a twentieth of the picture stays free on each side. ONE connected body, nothing loose, nothing floating, no ground, no stand. Large soft light from the upper left, open shadows, no cast shadow on the background, everything in focus."""

PIECES = {
    "boulder": Piece(
        0.6, 500, 512, False, "1:1",
        "one block of dark basalt, sixty centimetres across, freshly blasted out of a cliff: chunky, five or six large "
        "broken faces that meet in sharp chipped edges, stepped fractures, a few deep cracks, pores on the old outer face.",
    ),
    "slab": Piece(
        0.7, 400, 512, False, "3:2",
        "one broken plate of paving rock, seventy centimetres long, forty-five wide and twelve thick, torn out of the ground: "
        "worn flat upper face, rough torn underside, all sides broken in ragged steps, one corner split.",
    ),
    "splinter": Piece(
        0.4, 250, 512, False, "3:2",
        "one long splinter of dark flint, forty centimetres long and nine thick, lying: a dagger-like form with shell-shaped "
        "fracture faces, one thick blunt end, one sharp end, chipped edges.",
    ),
    "ice_cluster": Piece(
        1.6, 1600, 1024, True, "1:1",
        "a cluster of thick ice spikes that burst out of frozen ground, one metre sixty high: one great leaning spike, seven "
        "to nine smaller ones of very different length that fan out from one common broken base of ice; each with four to six "
        "uneven flat faces, chipped edges and a sharp tip as thick as a finger; opaque white frosted ice, like milky quartz.",
    ),
    "ice_shard": Piece(
        0.5, 300, 512, False, "3:2",
        "one shard of thick ice, fifty centimetres long and twelve thick, broken off a glacier: a long wedge with flat uneven "
        "faces, stepped fractures at the thick end, a sharp thin end; opaque white frosted ice, like milky quartz.",
    ),
    "meteor": Piece(
        1.2, 1200, 1024, False, "1:1",
        "one iron-stone meteorite, one metre twenty across: a heavy lopsided body with a blunt nose, deep thumb-shaped hollows "
        "melted into it, wide branching cracks that go deep, a rough burnt crust that has flaked off in places.",
    ),
    "thorns": Piece(
        1.8, 2400, 1024, True, "1:1",
        "three thick thorn roots that burst out of the ground, one metre eighty high: they rise from one common knotted foot, "
        "twist round each other and bend outwards like claws, as thick as an arm below and as a thumb at the tips; old split "
        "bark, about thirty stout curved thorns as long as a finger, no leaves.",
    ),
    "skull": Piece(
        0.5, 1500, 1024, True, "1:1",
        "the old dry skull of a large horned beast, fifty centimetres across the horns, with its lower jaw closed: two thick "
        "ridged horns that curl backwards, deep eye sockets, strong teeth, cracked and porous bone, one horn chipped.",
    ),
    "crater": Piece(
        3.0, 2600, 1024, True, "1:1",
        "a ring of broken rock ground, three metres across, pushed up from below by a blow: about fourteen thick jagged slabs of "
        "different size that stand tilted outwards around a hollow middle, all grown together at the foot by rubble; higher on "
        "one side, up to seventy centimetres; seen from about 35 degrees above so that the whole ring can be read.",
    ),
    "ghoul": Piece(
        1.9, 4000, 1024, True, "2:3",
        "a gaunt ghoul, a dried-out undead man one metre ninety tall, who stands upright with his feet a shoulder's width apart, "
        "head slightly lowered, both arms held clear of the body, about thirty degrees out, hands open with long bony "
        "fingers slightly bent: leathery grey-brown skin drawn tight over ribs, collar bones and knees, sunken face with a "
        "closed jaw, bald, torn stiff leather and rags wrapped tightly round hips and thighs down to the knees.",
        alive=True,
    ),
}  # fmt: skip
