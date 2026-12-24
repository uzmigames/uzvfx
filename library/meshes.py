"""Meshes made by code, as GLB: metres, +Y up. No clock and no chance from outside: the same bytes every time."""

from __future__ import annotations

import json
import math
import struct
from collections.abc import Callable

Point = tuple[float, float, float]
Corner = tuple[Point, Point, tuple[float, float]]  # position, normal, coordinates


def glb(name: str, corners: list[Corner], triangles: list[tuple[int, int, int]]) -> bytes:
    def column(part: int, form: str) -> bytes:
        return b"".join(struct.pack(form, *(value + 0.0 for value in corner[part])) for corner in corners)

    index = b"".join(struct.pack("<3H", *triangle) for triangle in triangles)
    parts = [(column(0, "<3f"), 34962), (column(1, "<3f"), 34962), (column(2, "<2f"), 34962), (index, 34963)]
    views, offset = [], 0
    for data, target in parts:
        views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(data), "target": target})
        offset += len(data) + -len(data) % 4
    axes = [[corner[0][axis] for corner in corners] for axis in range(3)]
    vectors = [{"componentType": 5126, "count": len(corners), "type": kind} for kind in ("VEC3", "VEC3", "VEC2")]
    document = {
        "asset": {"version": "2.0", "generator": "UzVFX library/meshes.py"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": name}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2}, "indices": 3}]}],
        "accessors": [
            {"bufferView": 0, **vectors[0], "min": [min(axis) for axis in axes], "max": [max(axis) for axis in axes]},
            {"bufferView": 1, **vectors[1]},
            {"bufferView": 2, **vectors[2]},
            {"bufferView": 3, "componentType": 5123, "count": len(triangles) * 3, "type": "SCALAR"},
        ],
        "bufferViews": views,
        "buffers": [{"byteLength": offset}],
    }
    text = json.dumps(document, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    binary = b"".join(data + b"\0" * (-len(data) % 4) for data, _ in parts)
    body = struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(binary), b"BIN\0") + binary
    return struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body


def unit(p: Point) -> Point:
    size = math.sqrt(p[0] ** 2 + p[1] ** 2 + p[2] ** 2) or 1
    return p[0] / size, p[1] / size, p[2] / size


def cross(a: Point, b: Point) -> Point:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def flat(name: str, faces: list[tuple[Point, Point, Point]]) -> bytes:
    """Every triangle with a normal of its own: stone and ice. Seen from outside the corners go counter-clockwise."""
    corners: list[Corner] = []
    for a, b, c in faces:
        u, v = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
        normal = unit((u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]))
        corners += [(a, normal, (0, 0)), (b, normal, (1, 0)), (c, normal, (0.5, 1))]
    return glb(name, corners, [(i, i + 1, i + 2) for i in range(0, len(corners), 3)])


def rough(p: Point, seed: int) -> float:
    """A number from 0 to 1 that belongs to a place."""
    value = math.sin(p[0] * 127.1 + p[1] * 311.7 + p[2] * 74.7 + seed * 19.19) * 43758.5453
    return value - math.floor(value)


def rock() -> bytes:
    """About 1 m across, with 80 hard faces."""
    t = (1 + math.sqrt(5)) / 2
    p: list[Point] = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t)]
    p += [(0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    ball = "0 11 5 0 5 1 0 1 7 0 7 10 0 10 11 1 5 9 5 11 4 11 10 2 10 7 6 7 1 8 "
    ball += "3 9 4 3 4 2 3 2 6 3 6 8 3 8 9 4 9 5 2 4 11 6 2 10 8 6 7 9 8 1"
    order = [int(i) for i in ball.split()]

    def shaped(q: Point) -> Point:
        q = unit(q)
        far = 0.34 + 0.2 * rough((round(q[0], 3), round(q[1], 3), round(q[2], 3)), 3)
        return q[0] * far * 1.25, q[1] * far * 0.8, q[2] * far

    def middle(a: Point, b: Point) -> Point:
        return unit((a[0] + b[0], a[1] + b[1], a[2] + b[2]))

    faces = []
    for i in range(0, 60, 3):
        a, b, c = (unit(p[j]) for j in order[i : i + 3])
        ab, bc, ca = middle(a, b), middle(b, c), middle(c, a)
        for face in ((a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)):
            faces.append((shaped(face[0]), shaped(face[1]), shaped(face[2])))
    return flat("rock", faces)


def crystal() -> bytes:
    """A spike 1 m high that stands on the ground, with six uneven sides."""
    low = [(0.17 * math.cos(i * math.pi / 3 + 0.2), 0.0, 0.17 * math.sin(i * math.pi / 3 + 0.2)) for i in range(6)]
    high = [(p[0] * 0.8 + 0.03, 0.55 + 0.2 * rough(p, 1), p[2] * 0.8) for p in low]
    faces: list[tuple[Point, Point, Point]] = []
    for i in range(6):
        j = (i + 1) % 6
        faces += [(low[i], high[j], low[j]), (low[i], high[i], high[j]), (high[i], (0.05, 1.0, 0.02), high[j])]
    return flat("crystal", faces)


def icicle(v: float) -> tuple[float, float]:
    """It hangs 1 m down from the origin, thick where it grew, with the rings that running water leaves."""
    rings = 1 + 0.11 * math.sin(v * 31) + 0.05 * math.sin(v * 73 + 1)
    return 0.085 * v**0.72 * rings * min(1.0, 0.35 + (1 - v) * 9), v - 1


def turned(name: str, sides: int, rows: int, at: Callable[[float], tuple[float, float]], low: float = 0) -> bytes:
    """A line turned around the up axis: `at` gives radius and height from 0 to 1.

    u goes around, and v along the line, from `low` to 1.
    """
    corners: list[Corner] = []
    for row in range(rows + 1):
        v = row / rows
        (r, h), (r0, h0), (r1, h1) = at(v), at(max(v - 0.01, 0)), at(min(v + 0.01, 1))
        out, up = h1 - h0, r0 - r1
        for side in range(sides + 1):
            angle = 2 * math.pi * side / sides
            x, z = math.cos(angle), math.sin(angle)
            corners.append(((x * r, h, z * r), unit((x * out, up, z * out)), (side / sides, low + (1 - low) * v)))
    triangles = []
    for row in range(rows):
        for side in range(sides):
            a = row * (sides + 1) + side
            b = a + sides + 1
            triangles += [(a, b, b + 1), (a, b + 1, a + 1)]
    return glb(name, corners, triangles)


def crescent(degrees: float, width: float) -> bytes:
    """Where a blade goes through the air: flat, 1 m of radius, `degrees` around forward, pointed at both ends.

    u runs with the blow, and v from the inner border to the tip.
    """
    steps, rows = 48, 6
    corners: list[Corner] = []
    for step in range(steps + 1):
        u = step / steps
        angle, wide = math.radians((u - 0.5) * degrees), max(width * math.sin(math.pi * u) ** 0.7, 0.002)
        for row in range(rows + 1):
            far = 1 - wide * (1 - row / rows)
            corners.append(((math.cos(angle) * far, 0.0, math.sin(angle) * far), (0, 1, 0), (u, row / rows)))
    triangles = []
    for step in range(steps):
        for row in range(rows):
            a = step * (rows + 1) + row
            b = a + rows + 1
            triangles += [(a, b, b + 1), (a, b + 1, a + 1)]
    return glb("crescent", corners, triangles)


def sheet(name: str, columns: int, rows: int, at: Callable[[float, float], Point]) -> bytes:
    """A sheet through the places that `at` gives for u and v, both from 0 to 1."""
    corners: list[Corner] = []
    for row in range(rows + 1):
        for column in range(columns + 1):
            u, v = column / columns, row / rows
            a, b = at(max(u - 0.01, 0), v), at(min(u + 0.01, 1), v)
            c, d = at(u, max(v - 0.01, 0)), at(u, min(v + 0.01, 1))
            x, y = [b[i] - a[i] for i in range(3)], [d[i] - c[i] for i in range(3)]
            normal = unit((y[1] * x[2] - y[2] * x[1], y[2] * x[0] - y[0] * x[2], y[0] * x[1] - y[1] * x[0]))
            corners.append((at(u, v), normal, (u, v)))
    triangles = []
    for row in range(rows):
        for column in range(columns):
            a0 = row * (columns + 1) + column
            b0 = a0 + columns + 1
            triangles += [(a0, b0, b0 + 1), (a0, b0 + 1, a0 + 1)]
    return glb(name, corners, triangles)


def strips(name: str, ways: list[tuple[Callable[[float, float], Point], Point]], steps: int, bolts: int = 0) -> bytes:
    """Bands along u, from 0 to 1, with v from one border to the other, each with the side that it faces. With `bolts`
    the picture is turned: v runs along the band, to that number, and u across, as the layer `strike` wants it."""
    corners: list[Corner] = []
    triangles = []
    for at, side in ways:
        first = len(corners)
        for step in range(steps + 1):
            u = step / steps
            corners += [(at(u, v), side, (v, u * bolts) if bolts else (u, v)) for v in (0.0, 0.5, 1.0)]
        for step in range(steps):
            for row in range(2):
                a = first + step * 3 + row
                triangles += [(a, a + 3, a + 4), (a, a + 4, a + 1)]
    return glb(name, corners, triangles)


def orbits(count: int, degrees: float, width: float) -> bytes:
    """Arcs of 1 m of radius, one behind the other, u with the turn. Each is two bands, one flat and one upright, so
    that it is seen from everywhere."""
    ways: list[tuple[Callable[[float, float], Point], Point]] = []
    for i in range(count):

        def angle(u: float, start: float = 2 * math.pi * i / count) -> float:
            return start + math.radians(degrees) * u

        def lying(u: float, v: float, angle: Callable[[float], float] = angle) -> Point:
            far = 1 + (v - 0.5) * width
            return math.cos(angle(u)) * far, 0.0, math.sin(angle(u)) * far

        def standing(u: float, v: float, angle: Callable[[float], float] = angle) -> Point:
            return math.cos(angle(u)), (v - 0.5) * width, math.sin(angle(u))

        ways += [(lying, (0, 1, 0)), (standing, (1, 0, 0))]
    return strips("orbits", ways, 24)


def dart(width: float) -> bytes:
    """What flies, 1 m long, u along +X to its head: two bands across each other."""

    def lying(u: float, v: float) -> Point:
        return u - 1, 0.0, (v - 0.5) * width

    def standing(u: float, v: float) -> Point:
        return u - 1, (v - 0.5) * width, 0.0

    return strips("dart", [(lying, (0, 1, 0)), (standing, (0, 0, 1))], 1)


def swing(begin: float, end: float, inner: float, wide: float) -> bytes:
    """The way of a blade in the upright plane, from `begin` to `end` degrees above forward, u with the blow: one band
    in the plane, from `inner` to 1, and one across it."""

    def place(u: float, far: float, side: float) -> Point:
        angle = math.radians(begin + (end - begin) * u)
        return math.cos(angle) * far, math.sin(angle) * far, side

    def along(u: float, v: float) -> Point:
        return place(u, inner + (1 - inner) * v, 0)

    def across(u: float, v: float) -> Point:
        return place(u, 0.5 + 0.5 * inner, (v - 0.5) * wide)

    return strips("swing", [(along, (0, 0, 1)), (across, (0, 1, 0))], 40)


FALL, JET = 5.2, 7.0  # metres that the water falls, and metres a second at which the jet leaves


def curtain(u: float, v: float) -> Point:
    """Water that runs over an edge and falls. v is the time: a picture that moves along it at one speed falls faster
    and faster, and is drawn out, as water is."""
    seconds = v * math.sqrt(FALL / 4.905)
    side = u * 2 - 1
    out = 1.15 * seconds * (1 - 0.35 * side * side) + 0.05 * math.sin(u * 19) * v
    return side * (1.25 + 0.12 * v), FALL - 4.905 * seconds * seconds, out


def jet(v: float) -> tuple[float, float]:
    """A jet that goes up and falls back all around, with v as the time."""
    seconds = v * JET / 4.905
    return 0.03 + 0.8 * seconds, JET * seconds - 4.905 * seconds * seconds


def hoops(name: str, ways: list[tuple[Callable[[float], Point], int, int, float, Callable[[float], float]]]) -> bytes:
    """Closed rods: for each its line from 0 to 1, how often it is cut along and around, how thick it is, and the u of
    each place."""
    corners: list[Corner] = []
    triangles = []
    for line, cuts, sides, thick, u in ways:
        first = len(corners)
        for cut in range(cuts + 1):
            at, before, after = line(cut / cuts), line((cut - 0.5) / cuts), line((cut + 0.5) / cuts)
            way = unit((after[0] - before[0], after[1] - before[1], after[2] - before[2]))
            middle = [sum(line(i / 8)[axis] for i in range(8)) / 8 for axis in range(3)]
            out = (at[0] - middle[0], at[1] - middle[1], at[2] - middle[2])
            along = sum(out[axis] * way[axis] for axis in range(3))
            out = unit((out[0] - along * way[0], out[1] - along * way[1], out[2] - along * way[2]))
            side = cross(way, out)
            for turn in range(sides + 1):
                angle = 2 * math.pi * turn / sides
                x, y = math.cos(angle), math.sin(angle)
                normal = (out[0] * x + side[0] * y, out[1] * x + side[1] * y, out[2] * x + side[2] * y)
                place = (at[0] + normal[0] * thick, at[1] + normal[1] * thick, at[2] + normal[2] * thick)
                corners.append((place, normal, (u(cut / cuts), 0.3 + 0.4 * turn / sides)))
        for cut in range(cuts):
            for turn in range(sides):
                a = first + cut * (sides + 1) + turn
                b = a + sides + 1
                triangles += [(a, a + 1, b + 1), (a, b + 1, b)]
    return glb(name, corners, triangles)


ANCHORS = [(-2.3, -1.7), (0.0, -1.7), (2.3, -1.7), (-2.3, 1.7), (0.0, 1.7), (2.3, 1.7)]  # the places of a grid 3 x 2
COLLAR, HIGH = 0.3, 1.05


def chains() -> bytes:
    """Six chains, from under the floor at `ANCHORS` to an iron ring that hangs 1.05 m high. u runs along each from
    0.35 in the ground to 1 at the ring, and each begins a little later than the one before it; it goes on around the
    ring, to a place where a picture that is tiled 14 times meets itself. v is around the rod."""
    ways: list[tuple[Callable[[float], Point], int, int, float, Callable[[float], float]]] = []
    for number, (x, z) in enumerate(ANCHORS):
        far = math.hypot(x, z)
        begin, end = (x * 1.06, -0.2, z * 1.06), (x / far * COLLAR, HIGH, z / far * COLLAR)
        links = round(math.dist(begin, end) / 0.17)

        def on(t: float, begin: Point = begin, end: Point = end) -> Point:
            x, y, z = (a + (b - a) * t for a, b in zip(begin, end, strict=True))
            return x, y - 0.14 * math.sin(math.pi * t), z

        for link in range(links):
            middle, half = (link + 0.5) / links, 0.5 / links
            a, b = on(middle - half), on(middle + half)
            way = unit((b[0] - a[0], b[1] - a[1], b[2] - a[2]))
            place, level = on(middle), unit(cross(way, (0.0, 1.0, 0.0)))
            tilt = math.radians(90 * (link % 2) + 14 * math.sin(link * 2.4 + number))
            upright = cross(level, way)
            wide = [level[axis] * math.cos(tilt) + upright[axis] * math.sin(tilt) for axis in range(3)]

            def line(t: float, at: Point = place, way: Point = way, wide: tuple[float, ...] = tuple(wide)) -> Point:
                x, y = math.cos(2 * math.pi * t), math.sin(2 * math.pi * t)
                long, across = 0.055 * (1 if x > 0 else -1) * min(abs(x) * 3, 1) + 0.055 * x, 0.066 * y
                return (
                    at[0] + way[0] * long + wide[0] * across,
                    at[1] + way[1] * long + wide[1] * across,
                    at[2] + way[2] * long + wide[2] * across,
                )

            late = 0.35 + 0.03 * number

            def along(
                t: float,
                at: Point = place,
                way: Point = way,
                line: Callable[[float], Point] = line,
                u: float = late + (1 - late) * middle,
                wide: float = (1 - late) / math.dist(begin, end),
            ) -> float:
                return u + wide * sum((p - q) * w for p, q, w in zip(line(t), at, way, strict=True))

            ways.append((line, 12, 5, 0.021, along))

    def ring(t: float) -> Point:
        return math.cos(2 * math.pi * t) * COLLAR, HIGH, math.sin(2 * math.pi * t) * COLLAR

    return hoops("chains", [*ways, (ring, 28, 8, 0.045, lambda t: 1 + 3 / 14 * t)])


def cage() -> bytes:
    """A ball of 1 m of radius out of nine arcs that lie over it at different heights, each two bolts long."""
    ways: list[tuple[Callable[[float, float], Point], Point]] = []
    for i in range(9):
        turn, tilt = i * 2.4, 0.5 + i * 0.29
        pole = (math.sin(turn) * math.sin(tilt), math.cos(tilt), math.cos(turn) * math.sin(tilt))
        side = unit(cross(pole, (0.31, 0.2, 0.93)))
        third, off = cross(pole, side), 0.55 * math.sin(i * 1.7)

        def band(u: float, v: float, a: Point = side, b: Point = third, c: Point = pole, off: float = off) -> Point:
            angle, lift = 2 * math.pi * 0.62 * u, off + (v - 0.5) * 0.55
            far = 0.8 + 0.24 * math.sin(angle * 1.7 + off * 9)
            flat = far * math.sqrt(max(1 - lift * lift, 0.05))
            x, y, lift = math.cos(angle) * flat, math.sin(angle) * flat, lift * far
            return (
                a[0] * x + b[0] * y + c[0] * lift,
                a[1] * x + b[1] * y + c[1] * lift,
                a[2] * x + b[2] * y + c[2] * lift,
            )

        ways.append((band, pole))
    return strips("cage", ways, 20, 2)


def lash() -> bytes:
    """A ring of 1 m of radius, twelve bolts long, of a band that lies and one that stands."""

    def lying(u: float, v: float) -> Point:
        far = 1 + (v - 0.5) * 0.4
        return math.cos(2 * math.pi * u) * far, 0.0, math.sin(2 * math.pi * u) * far

    def standing(u: float, v: float) -> Point:
        return math.cos(2 * math.pi * u), (v - 0.5) * 0.3, math.sin(2 * math.pi * u)

    return strips("lash", [(lying, (0, 1, 0)), (standing, (1, 0, 0))], 72, 12)


MESHES: dict[str, Callable[[], bytes]] = {
    "rock": rock,
    "crystal": crystal,
    "icicle": lambda: turned("icicle", 7, 18, icicle),
    # Flat on the ground, 1 m of radius: v goes from the inner border to the outer one.
    "ring": lambda: turned("ring", 64, 4, lambda v: (0.55 + 0.45 * v, 0.0)),
    "orbits": lambda: orbits(3, 116, 1.0),
    "dart": lambda: dart(0.62),
    "arc": lambda: orbits(1, 150, 0.85),
    "swing": lambda: swing(212, -36, 0.55, 0.4),
    # A wall without floor, 1 m of radius and 1 m high. v goes up from 0.5, so a mask that is strong in the middle of a
    # picture is strong at the foot of the wall.
    "wall": lambda: turned("wall", 64, 8, lambda v: (1.0 - 0.12 * v * v, v), 0.5),
    # Half a ball of 1 m.
    "dome": lambda: turned("dome", 48, 16, lambda v: (math.cos(v * math.pi / 2), math.sin(v * math.pi / 2))),
    # A ball 1 m across.
    "ball": lambda: turned("ball", 24, 12, lambda v: (0.5 * math.sin(v * math.pi), -0.5 * math.cos(v * math.pi))),
    "crescent": lambda: crescent(230, 0.6),
    # Flat on the ground, 1 m wide: u runs along +Y and v along -X, as on a sprite that lies there.
    "plane": lambda: sheet("plane", 1, 1, lambda u, v: (0.5 - v, 0.0, u - 0.5)),
    # Water in a hollow, 1 m of radius and 10 cm deep: flat, and lower at its shore, where v is 0.
    "pool": lambda: turned("pool", 48, 12, lambda v: (1.0 - v, 0.1 - 0.13 * (1 - v) ** 8)),
    "curtain": lambda: sheet("curtain", 24, 24, curtain),
    "jet": lambda: turned("jet", 32, 32, jet),
    "chains": chains,
    "cage": cage,
    "lash": lash,
    # A funnel that opens upwards, 1 m high.
    "funnel": lambda: turned("funnel", 48, 16, lambda v: (0.05 + 0.27 * v**1.7, v)),
}
