"""Colour and shine for the pieces: the surfaces of `library.models.surfaces`, laid on each mesh from three sides.

    zig-out/models/venv/Scripts/python.exe -B -m library.models.skin [name ...]    library/models/<name>_skin.png

For `shaders/layers/skin.hlsl`. The colour is kept around a third, so that the colour of the particle stays the mean of
the piece; alpha is how it shines. What the relief knows is used: earth stays in hollows, edges are worn. The
Python is that of `library.models.low`.
"""

from __future__ import annotations

import json
import struct
import sys
from concurrent.futures import ProcessPoolExecutor
from typing import Any, NamedTuple

import numpy as np
from PIL import Image
from scipy import ndimage

from library.models.low import filled, painted, unit
from library.models.picture import HERE
from library.models.pieces import PIECES
from library.models.surfaces import SURFACES

Numbers = Any  # an array of numpy
MEAN = 1 / 3
COLOURED = 0.5  # how much of the colour of the photographs is kept: the game is nearly grey


class Skin(NamedTuple):
    surface: str
    shine: tuple[float, float]  # of what is dark in the surface, and of what is bright
    earth: float = 0.6  # how much of it lies in the hollows
    worn: float = 0.5  # how much lighter the edges are
    back: str = ""  # another surface on the side that faces -Z, for a plate that was torn out


SKINS = {
    "boulder": Skin("basalt", (0.12, 0.42)),
    "slab": Skin("paving", (0.38, 0.12), back="earth"),
    "splinter": Skin("flint", (0.6, 0.25), earth=0.35),
    "ice_cluster": Skin("ice", (0.9, 0.45), earth=0, worn=0.35),
    "ice_shard": Skin("ice", (0.9, 0.45), earth=0, worn=0.35),
    "meteor": Skin("crust", (0.15, 0.6), earth=0.15, worn=0.9),
    "thorns": Skin("bark", (0.1, 0.35), worn=0.6),
    "skull": Skin("bone", (0.12, 0.45), earth=0.8, worn=0.4),
    "crater": Skin("paving", (0.35, 0.12), earth=0.9),
    "ghoul": Skin("hide", (0.2, 0.4), earth=0.7, worn=0.35),
}
TILES = {"iron": Skin("iron", (0.3, 0.75))}  # not for one mesh: they repeat


def linear(picture: Numbers) -> Numbers:
    return np.where(picture <= 0.04045, picture / 12.92, ((picture + 0.055) / 1.055) ** 2.4)


def written(light: Numbers) -> Numbers:
    return np.where(light <= 0.0031308, light * 12.92, 1.055 * np.maximum(light, 0) ** (1 / 2.4) - 0.055)


def bright(colour: Numbers) -> Numbers:
    return colour @ [0.2126, 0.7152, 0.0722]


def tile(name: str) -> Numbers:
    """The surface in linear light, without a border: near its edges a copy that is moved by half takes over, first
    where that copy is the brighter one, so that grains stay whole."""
    picture = linear(np.asarray(Image.open(HERE / "surfaces" / f"{name}.jpg").convert("RGB")).astype(float) / 255)
    # Wide light and dark parts would show as a pattern.
    size = len(picture)
    small = picture.reshape(size // 16, 16, size // 16, 16, 3).mean((1, 3))
    small = ndimage.gaussian_filter(small, (9, 9, 0), mode="wrap")
    wide = ndimage.zoom(small, (16, 16, 1), order=1, mode="grid-wrap", grid_mode=True)
    picture = picture * (picture.mean((0, 1)) / wide) ** 0.7
    moved = np.roll(picture, (size // 2, size // 2), (0, 1))
    way = np.abs(np.arange(size) + 0.5 - size / 2) / (size / 2)
    border = np.maximum(way[:, None], way[None, :])
    grain = bright(moved) - bright(picture)
    share = np.clip((border - 0.86) / 0.1 + 1.2 * grain / grain.std() * 0.12, 0, 1) * (border > 0.7)
    share = np.where(border > 0.985, 1, share)[..., None]
    return picture * (1 - share) + moved * share


def looked_up(picture: Numbers, at: Numbers) -> Numbers:
    """The picture at places that count in whole pictures, and repeat."""
    size = len(picture)
    where = (at % 1) * size - 0.5
    low = np.floor(where).astype(int)
    part = where - low
    total = 0
    for x, y in ((0, 0), (1, 0), (0, 1), (1, 1)):
        weight = np.abs(1 - x - part[:, 0]) * np.abs(1 - y - part[:, 1])
        total = total + picture[(low[:, 1] + y) % size, (low[:, 0] + x) % size] * weight[:, None]
    return total


def laid(name: str, at: Numbers, out: Numbers) -> Numbers:
    """The surface on a body, from three sides: each place takes most from the side that it faces."""
    picture, wide = tile(name), SURFACES[name][0] / 100
    weights = np.abs(out) ** 6
    weights /= weights.sum(1, keepdims=True)
    x, y, z = (at / wide).T
    sides = ((z + 0.31, -y), (x, z + 0.57), (x + 0.73, -y))
    return sum(looked_up(picture, np.stack(side, 1)) * weights[:, k : k + 1] for k, side in enumerate(sides))


def cloudy(at: Numbers, size: float) -> Numbers:
    """Soft spots of about `size` metres, -1 to 1."""
    dice, total = np.random.default_rng(8), np.zeros(len(at))
    for _ in range(24):
        way = unit(dice.normal(size=3)) * dice.uniform(0.6, 1.6) * 2 * np.pi / size
        total += np.sin(at @ way + dice.uniform(0, 2 * np.pi))
    return total / 5


def mesh(name: str) -> tuple[Numbers, Numbers, Numbers, Numbers]:
    data = (HERE / f"{name}.glb").read_bytes()
    length = struct.unpack_from("<I", data, 12)[0]
    head, start = json.loads(data[20 : 20 + length]), 28 + length

    def column(accessor: int, kind: str, wide: int) -> Numbers:
        about = head["accessors"][accessor]
        offset = start + head["bufferViews"][about["bufferView"]]["byteOffset"]
        return np.frombuffer(data, kind, about["count"] * (wide if kind == "<f4" else 1), offset).reshape(-1, wide)

    return column(0, "<f4", 3), column(1, "<f4", 3), column(2, "<f4", 2), column(3, "<u2", 3).astype(int)


def finished(colour: Numbers, skin: Skin, driver: Numbers) -> Numbers:
    """Colour around `MEAN` and the shine, as bytes."""
    low, high = np.percentile(driver, (5, 95))
    shine = skin.shine[0] + (skin.shine[1] - skin.shine[0]) * np.clip((driver - low) / (high - low), 0, 1)
    grey = bright(colour)[:, None]
    colour = grey + (colour - grey) * COLOURED
    colour = written(np.clip(colour * (MEAN / bright(colour).mean()), 0, 1))
    return np.round(np.concatenate([colour, shine[:, None]], 1) * 255).astype(np.uint8)


def make(name: str) -> str:
    if name in TILES:
        colour = tile(TILES[name].surface)
        picture = finished(colour.reshape(-1, 3), TILES[name], bright(colour).ravel()).reshape(*colour.shape[:2], 4)
        Image.fromarray(picture, "RGBA").resize((512, 512), Image.Resampling.LANCZOS).save(HERE / f"{name}_skin.png")
        return name
    skin = SKINS[name]
    relief = np.asarray(Image.open(HERE / f"{name}.png")).astype(float) / 255
    size = len(relief)
    corner, normal, uv, faces = mesh(name)
    owner, share = painted(uv.astype(float), faces, size)
    known = owner >= 0
    corners, weights = faces[owner[known]], share[known][..., None]
    at, out = (corner[corners] * weights).sum(1), unit((normal[corners] * weights).sum(1))
    openness, height = relief[known][:, 2], relief[known][:, 3]

    colour = laid(skin.surface, at, out)
    driver = bright(colour)
    long = PIECES[name].metres
    if skin.back:
        torn = np.clip((-out[:, 2:] + 0.25 + 0.25 * cloudy(at, long / 4)[:, None]) * 4, 0, 1)
        colour = colour * (1 - torn) + laid(skin.back, at, out) * torn
    colour = colour * (1 + 0.22 * cloudy(at, long / 2)[:, None])
    # Edges are lighter, and have less colour.
    edge = np.clip((height - 0.56) / 0.3, 0, 1)[:, None] * skin.worn
    grey = bright(colour)[:, None]
    colour = colour * (1 - edge) + (grey * 0.6 + colour * 0.4) * 1.9 * edge
    if skin.earth:
        ground = laid("earth", at, out)
        ground *= 0.8 * bright(colour).mean() / bright(ground).mean()
        hollow = np.clip((0.5 - height) / 0.22, 0, 1) * np.clip((0.95 - openness) / 0.35, 0, 1)
        hollow = np.clip(hollow * 1.4 + 0.35 * cloudy(at, long / 5) * hollow, 0, 1)[:, None] * skin.earth
        colour, driver = colour * (1 - hollow) + ground * hollow, driver * (1 - hollow[:, 0])
    picture = np.zeros((size, size, 4), np.uint8)
    picture[known] = finished(colour, skin, driver)
    Image.fromarray(filled(picture, known), "RGBA").save(HERE / f"{name}_skin.png", optimize=True)
    return name


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        for made in pool.map(make, sys.argv[1:] or [*SKINS, *TILES]):
            print(made, flush=True)
