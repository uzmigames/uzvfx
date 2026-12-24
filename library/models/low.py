"""From the high to what an effect uses: a light mesh with coordinates, and one picture with its relief.

    zig-out/models/venv/Scripts/python.exe -B -m library.models.low [name ...]

Written: library/models/<name>.glb, and <name>.png for `shaders/layers/carved.hlsl`: red and green where a place faces,
blue how open a place is, alpha how high it lies. Both go into git: the high is not the same on another card.

It needs a Python of its own: numpy, scipy, scikit-image, pillow, xatlas (cuts and packs the coordinates),
fast-simplification (takes triangles away) and embreex (casts rays); see library/README.md.
"""

from __future__ import annotations

import json
import struct
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import embreex.rtcore_scene as scenes
import fast_simplification
import numpy as np
import xatlas
from embreex.mesh_construction import TriangleMesh
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree
from skimage import measure

from library.meshes import glb
from library.models.high import WORK
from library.models.picture import HERE
from library.models.pieces import PIECES, Piece

Numbers = Any  # an array of numpy
HALF = 48  # rays for each half of the sphere
SHARP = 2  # rays across a pixel of the relief
FINE = 0.75  # cells for each pixel of the relief, along the longest side: what lies in the same one becomes one corner
CELLS = 256  # along the longest side, for the skin that the triangles are taken from
BALL = 3.0  # cells
SIGHTS, SEEN = 128, 0.05  # ways to look out of a place, and the share of them that makes it a part of the outside


def unit(v: Numbers) -> Numbers:
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def across(v: Numbers, f: Numbers) -> Numbers:
    """Of each face: its normal, as long as twice its area."""
    return np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])


def normals(v: Numbers, f: Numbers) -> Numbers:
    """Of the corners: the mean of their faces, by area. A face turned against its neighbours counts as they do."""
    face, corner = across(v, f), f.ravel()
    like = np.zeros_like(v)
    like[corner] = np.repeat(face, 3, 0)
    same = np.where((np.repeat(face, 3, 0) * like[corner]).sum(1) < 0, -1.0, 1.0)
    return unit(np.stack([np.bincount(corner, np.repeat(face[:, k], 3) * same, len(v)) for k in range(3)], 1))


def gathered(file: Path, cells: int) -> tuple[Numbers, Numbers]:
    """The high as TRELLIS.2 writes it, 30 to 100 million triangles, with one corner for all that lie close together."""
    with file.open("rb") as stream:
        length = struct.unpack("<12xI4x", stream.read(20))[0]
        head = json.loads(stream.read(length))
    primitive, start = head["meshes"][0]["primitives"][0], 28 + length

    def column(accessor: int, kind: str) -> Numbers:
        about = head["accessors"][accessor]
        offset = start + head["bufferViews"][about["bufferView"]].get("byteOffset", 0) + about.get("byteOffset", 0)
        return np.memmap(
            file, kind, "r", offset, (about["count"], 3) if about["type"] == "VEC3" else (about["count"] // 3, 3)
        )

    points, faces = column(primitive["attributes"]["POSITION"], "<f4"), column(primitive["indices"], "<u4")
    low = points.min(0)
    place = ((points - low) * (cells / np.ptp(points, 0).max())).astype(np.int64)
    key = (place[:, 0] * (cells + 1) + place[:, 1]) * (cells + 1) + place[:, 2]
    del place
    _, group, count = np.unique(key, return_inverse=True, return_counts=True)
    v = np.stack([np.bincount(group, points[:, k]) / count for k in range(3)], 1)
    # Each face once, whichever way it is turned.
    chance, kept, seen = np.random.default_rng(3).integers(1, 2**63, len(v), np.uint64), [], []
    for part in range(0, len(faces), 1 << 24):
        f = group[faces[part : part + (1 << 24)]]
        f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0])]
        names = chance[f].sum(1)
        first = np.unique(names, return_index=True)[1]
        kept.append(f[first])
        seen.append(names[first])
    first = np.unique(np.concatenate(seen), return_index=True)[1]
    return v, np.concatenate(kept)[first]


def placed(v: Numbers, piece: Piece) -> Numbers:
    """In metres, +Y up, with its origin where an effect wants to hold it."""
    if piece.stands:
        middle = (v.min(0) + v.max(0)) / 2
        middle[1] = v[:, 1].min()
        v = v - middle
        if piece.alive:  # the photograph is from the front, which lies along Z; a body looks along X, which is forward
            v = v[:, [2, 1, 0]] * [1, 1, -1]
    else:
        v = v - v.mean(0)
        axes = np.linalg.svd(v[:: max(1, len(v) // 20000)], full_matrices=False)[2]
        axes[2] = np.cross(axes[0], axes[1])
        v = v @ axes.T  # the longest way lies along X, which is forward
        ends = [
            np.ptp(v[side][:, 1:], 0).prod() for side in (v[:, 0] > 0.5 * v[:, 0].max(), v[:, 0] < 0.5 * v[:, 0].min())
        ]
        if ends[0] > ends[1]:  # the thin end goes first
            v = v * [-1, 1, -1]
    return v * (piece.metres / np.ptp(v, 0).max())


def sight(empty: Numbers) -> Numbers:
    """The share of the ways that lead out of each empty cell without meeting anything."""
    total = np.zeros(empty.shape, np.uint8)
    i = np.arange(SIGHTS) + 0.5
    z, a = 1 - 2 * i / SIGHTS, np.pi * (1 + 5**0.5) * i
    side = np.sqrt(1 - z * z)
    for way in np.stack([side * np.cos(a), side * np.sin(a), z], 1):
        axis = int(np.argmax(np.abs(way)))
        turned, count = np.moveaxis(empty, axis, 0), np.moveaxis(total, axis, 0)
        if way[axis] < 0:
            turned, count = turned[::-1], count[::-1]
        slope = np.delete(way, axis) / abs(way[axis])
        # From the last layer back to the first: a cell sees out if it is empty and the next one on its way does.
        open_ = turned[-1].copy()
        count[-1] += open_
        for layer in range(len(turned) - 2, -1, -1):
            step = np.round((layer + 1) * slope).astype(int) - np.round(layer * slope).astype(int)
            grown = np.pad(open_, 1, constant_values=True)
            open_ = (
                turned[layer]
                & grown[1 + step[0] : 1 + step[0] + open_.shape[0], 1 + step[1] : 1 + step[1] + open_.shape[1]]
            )
            count[layer] += open_
    return total / SIGHTS


class Space:
    """The air around the high, in cells: where something is, and how much of the outside is seen from there."""

    def __init__(self, v: Numbers, f: Numbers) -> None:
        self.cell = np.ptp(v, 0).max() / CELLS
        self.margin = int(BALL) + 3
        self.low = v.min(0) - self.margin * self.cell
        self.empty = np.ones(np.ceil(np.ptp(v, 0) / self.cell).astype(int) + 2 * self.margin + 1, bool)
        for points in (v, v[f].mean(1)):
            self.empty[self.at(points)] = False
        self.sight = sight(self.empty)

    def at(self, points: Numbers) -> tuple[Numbers, ...]:
        return tuple(((points - self.low) / self.cell).astype(int).T)

    def outside(self, v: Numbers, f: Numbers) -> Numbers:
        """The faces that something can see, turned to the side that sees more. Nearly half of them lie inside."""
        middle, way = v[f].mean(1), unit(across(v, f)) * 1.8 * self.cell
        front, back = self.sight[self.at(middle + way)], self.sight[self.at(middle - way)]
        f = np.where((front < back)[:, None], f[:, ::-1], f)
        return f[np.maximum(front, back) >= 0.01]

    def skin(self) -> tuple[Numbers, Numbers]:
        """One closed skin around the high, as a ball feels it that rolls over it: what the ball cannot enter is full,
        and so is what hardly anybody can look into. The high is a thin shell with an inside, with tunnels, slits and
        loose sheets, where no triangle can be taken away."""
        empty = self.empty & (self.sight >= SEEN)
        parts = ndimage.label(ndimage.distance_transform_edt(empty) > BALL)[0]  # where its middle can be
        parts, count = ndimage.label(ndimage.distance_transform_edt(parts != parts[0, 0, 0]) > BALL)
        solid = parts == np.argmax(np.bincount(parts.ravel())[1:]) + 1 if count > 1 else parts > 0
        skin, faces, _, _ = measure.marching_cubes(ndimage.gaussian_filter(solid.astype(np.float32), 0.7), 0.5)
        skin = (skin + 0.5) * self.cell + self.low
        if (skin[faces[:, 0]] * np.cross(skin[faces[:, 1]], skin[faces[:, 2]])).sum() < 0:
            faces = faces[:, ::-1]
        return skin, faces


def reduced(v: Numbers, space: Space, triangles: int) -> tuple[Numbers, Numbers]:
    skin, faces = space.skin()
    for haste in (3, 5, 7):  # how fast it forgives an error: the careful ways may stop too early
        low, left = fast_simplification.simplify(
            skin.astype(np.float32), faces.astype(np.int32), target_count=triangles, agg=haste
        )
        if len(left) <= 1.1 * triangles:
            break
    # The skin is round and a little too large: its corners go back to the high.
    away, near = cKDTree(v).query(low)
    first = np.zeros(len(low), bool)
    first[np.unique(near, return_index=True)[1]] = True  # one corner for each place
    moved = first & (away < 3 * space.cell)
    return np.where(moved[:, None], v[near], low).astype(float), left.astype(np.int64)


def unwrapped(v: Numbers, f: Numbers, size: int) -> tuple[Numbers, Numbers, Numbers]:
    """For each new corner the old one and its place in the picture, and the faces."""
    atlas = xatlas.Atlas()
    atlas.add_mesh(v.astype(np.float32), f.astype(np.uint32), normals(v, f).astype(np.float32))
    charts, pack = xatlas.ChartOptions(), xatlas.PackOptions()
    charts.max_cost, charts.max_iterations = 4, 4
    pack.resolution, pack.padding, pack.create_image = size, 6, False
    atlas.generate(charts, pack)
    if atlas.atlas_count != 1:
        raise ValueError(f"the coordinates need {atlas.atlas_count} pictures")
    old, faces, uv = atlas[0]
    return old.astype(np.int64), faces.astype(np.int64), uv.astype(float)


def painted(uv: Numbers, f: Numbers, size: int) -> tuple[Numbers, Numbers]:
    """For each pixel its triangle, or -1, and its place in it."""
    owner, share = np.full((size, size), -1), np.zeros((size, size, 3))
    for i, (a, b, c) in enumerate(uv[f] * size - 0.5):
        low, high = (
            np.floor(np.minimum(np.minimum(a, b), c)).astype(int),
            np.ceil(np.maximum(np.maximum(a, b), c)).astype(int),
        )
        x, y = np.meshgrid(*(np.arange(max(0, low[k]), min(size - 1, high[k]) + 1) for k in (0, 1)))
        area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(area) < 1e-12 or not x.size:
            continue
        second = ((x - a[0]) * (c[1] - a[1]) - (y - a[1]) * (c[0] - a[0])) / area
        third = ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])) / area
        weights = np.stack([1 - second - third, second, third], -1)
        inside = weights.min(-1) >= -1e-9
        owner[y[inside], x[inside]], share[y[inside], x[inside]] = i, weights[inside]
    return owner, share


class Solid:
    """The high, asked by rays."""

    def __init__(self, v: Numbers, f: Numbers) -> None:
        self.corner, self.f, self.face = normals(v, f), f, across(v, f)
        self.scene = scenes.EmbreeScene()
        TriangleMesh(self.scene, v[f].astype(np.float32))

    def cast(self, at: Numbers, way: Numbers, most: float) -> dict[str, Numbers]:
        far = np.full(len(at), most, np.float32)
        found: dict[str, Numbers] = self.scene.run(at.astype(np.float32), way.astype(np.float32), dists=far, output=1)
        return found

    def normal(self, found: dict[str, Numbers]) -> Numbers:
        hit = found["primID"]
        u, v = found["u"][:, None], found["v"][:, None]
        face = self.face[hit]
        a, b, c = (n * np.where((n * face).sum(1) < 0, -1, 1)[:, None] for n in self.corner[self.f[hit]].swapaxes(0, 1))
        return unit(a * (1 - u - v) + b * u + c * v)


def projected(high: Solid, at: Numbers, out: Numbers, reach: float) -> tuple[Numbers, Numbers, Numbers]:
    """What of the high lies over a place of the low: whether there is any, where, and its normal."""
    met, where, faces = np.zeros(len(at), bool), at.copy(), out.copy()
    for far in (reach, reach * 3):
        todo = np.flatnonzero(~met)
        found = high.cast(at[todo] + out[todo] * far, -out[todo], 2 * far)
        normal = high.normal(found)
        good = (found["primID"] >= 0) & ((normal * out[todo]).sum(1) > 0)
        chosen = todo[good]
        met[chosen], faces[chosen] = True, normal[good]
        where[chosen] = at[chosen] + out[chosen] * (far - found["tfar"][good])[:, None]
    return met, where, faces


def half_sphere(count: int) -> Numbers:
    """Ways around +Z, more of them near it, as light that comes from everywhere counts."""
    i = np.arange(count) + 0.5
    r, a = np.sqrt(i / count), np.pi * (1 + 5**0.5) * i
    return np.stack([r * np.cos(a), r * np.sin(a), np.sqrt(1 - r * r)], 1)


def met_share(high: Solid, at: Numbers, normal: Numbers, reach: float, gap: float) -> Numbers:
    """How many of the ways on the side of `normal` meet the high within `reach`; the nearer, the more it counts."""
    side = unit(np.cross(normal, np.where(np.abs(normal[:, :1]) < 0.9, [[1.0, 0, 0]], [[0, 1.0, 0]])))
    other, total = np.cross(normal, side), np.zeros(len(at))
    turn = np.random.default_rng(5).uniform(0, 2 * np.pi, len(at))  # another turn in each pixel: grain and not rings
    c, s = np.cos(turn)[:, None], np.sin(turn)[:, None]
    side, other = side * c + other * s, other * c - side * s
    for x, y, z in half_sphere(HALF):
        found = high.cast(at + normal * gap, side * x + other * y + normal * z, reach)
        near = np.where(found["primID"] >= 0, 1 - np.clip(found["tfar"] / reach, 0, 1) ** 2, 0)
        total += near
    return total / HALF


def filled(picture: Numbers, known: Numbers) -> Numbers:
    """What lies between the islands takes the colour of the nearest one, so that a small copy does not mix it in."""
    near = ndimage.distance_transform_edt(~known, return_distances=False, return_indices=True)
    taken: Numbers = picture[tuple(near)]
    return taken


def make(name: str) -> str:
    start, piece = time.time(), PIECES[name]
    v, f = gathered(WORK / f"{name}-trellis.glb", round(FINE * piece.pixels))
    v = placed(v, piece)
    space = Space(v, f)
    f = space.outside(v, f)
    size, long = piece.pixels, piece.metres
    low, faces = reduced(v, space, piece.triangles)
    smooth = normals(low, faces)
    old, faces, uv = unwrapped(low, faces, size)
    low, smooth = low[old], smooth[old]

    owner, share = painted(uv, faces, size)
    known = owner >= 0
    corners, weights = faces[owner[known]], share[known][..., None]
    at, out = (low[corners] * weights).sum(1), unit((smooth[corners] * weights).sum(1))
    a, b, c = (low[corners[:, k]] for k in range(3))
    p, q = uv[corners[:, 1]] - uv[corners[:, 0]], uv[corners[:, 2]] - uv[corners[:, 0]]
    turned = np.sign(p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0])[:, None]
    right = ((b - a) * q[:, 1:] - (c - a) * p[:, 1:]) * turned
    down = ((c - a) * p[:, :1] - (b - a) * q[:, :1]) * turned
    right, down = (unit(way - out * (way * out).sum(1, keepdims=True)) for way in (right, down))

    high, reach = Solid(v, f), 0.02 * long
    met, where, _ = projected(high, at, out, reach)
    bent, pixel = np.zeros_like(at), [np.linalg.norm(w, axis=1) for w in (b - a, c - a)]
    step = (
        np.median(np.concatenate(pixel) / np.concatenate([np.linalg.norm(p, axis=1), np.linalg.norm(q, axis=1)])) / size
    )
    for x in (np.arange(SHARP) + 0.5) / SHARP - 0.5:
        for y in (np.arange(SHARP) + 0.5) / SHARP - 0.5:
            bent += projected(high, at + (right * x + down * y) * step, out, reach)[2]
    bent = unit(bent)

    # Two ways that need not stand square to each other: their shares of what lies along the surface.
    along = bent - out * (bent * out).sum(1, keepdims=True)
    m, r, d = (right * down).sum(1), (along * right).sum(1), (along * down).sum(1)
    skew = np.maximum(1 - m * m, 0.05)
    relief = np.stack([(r - m * d) / skew, (d - m * r) / skew], 1)
    relief /= np.maximum(np.linalg.norm(relief, axis=1, keepdims=True), 1)

    gap = 0.001 * long
    openness = 1 - met_share(high, where, bent, 0.35 * long, gap)
    hollow = met_share(high, where, bent, 0.05 * long, gap)
    edge = met_share(high, where, -bent, 0.05 * long, gap)
    height = 0.5 - 0.5 * hollow / max(np.percentile(hollow, 99), 0.05) + 0.5 * edge / max(np.percentile(edge, 99), 0.05)

    picture = np.zeros((size, size, 4))
    picture[known] = np.concatenate([relief * 127 + 128, openness[:, None] * 255, height[:, None] * 255], 1)
    picture = filled(np.clip(np.round(picture), 0, 255).astype(np.uint8), known)
    Image.fromarray(picture, "RGBA").save(HERE / f"{name}.png", optimize=True)
    points = [
        (tuple(p), tuple(n), tuple(t)) for p, n, t in zip(low.tolist(), smooth.tolist(), uv.tolist(), strict=True)
    ]
    (HERE / f"{name}.glb").write_bytes(glb(name, points, [tuple(t) for t in faces.tolist()]))
    return (
        f"{name}: {len(f)} -> {len(faces)} triangles, {len(low)} corners, {known.mean():.0%} of the picture, "
        f"{1 - met.mean():.2%} not met, {time.time() - start:.0f} s"
    )


if __name__ == "__main__":
    names = sys.argv[1:] or [name for name in PIECES if (WORK / f"{name}-trellis.glb").exists()]
    with ProcessPoolExecutor(2) as pool:
        for line in pool.map(make, names):
            print(line, flush=True)
