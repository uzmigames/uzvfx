"""Makes the textures and the mesh of the brazier fixture, and copies its layers from shaders/layers.

    python tests/fixtures/brazier_assets.py
    zig-out/bin/uzvfx.exe pack tests/fixtures/brazier --update-hashes --out zig-out/brazier.uzvc

Only the standard library, and no clock or random source: the same files every time.
"""

from __future__ import annotations

import json
import math
import struct
import zlib
from itertools import pairwise
from pathlib import Path

FOLDER = Path(__file__).resolve().parent / "brazier"
LAYERS = Path(__file__).resolve().parents[2] / "shaders" / "layers"


def png(width: int, height: int, channels: int, pixels: bytes) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    row = width * channels
    lines = b"".join(b"\0" + pixels[y * row : (y + 1) * row] for y in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, {1: 0, 3: 2, 4: 6}[channels], 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(lines, 9)) + chunk(b"IEND", b"")


def cell(x: int, y: int, seed: int) -> float:
    value = (x * 73856093 ^ y * 19349663 ^ seed * 83492791) & 0xFFFFFFFF
    value = (value ^ value >> 16) * 0x7FEB352D & 0xFFFFFFFF
    value = (value ^ value >> 15) * 0x846CA68B & 0xFFFFFFFF
    return ((value ^ value >> 16) & 0xFFFF) / 65535


def noise(u: float, v: float, cells: int, seed: int) -> float:
    """Value noise that repeats after 0..1."""
    x, y = u * cells, v * cells
    i, j = int(x), int(y)
    f, g = x - i, y - j
    f, g = f * f * (3 - 2 * f), g * g * (3 - 2 * g)

    def at(a: int, b: int) -> float:
        return cell(a % cells, b % cells, seed)

    top = at(i, j) * (1 - f) + at(i + 1, j) * f
    bottom = at(i, j + 1) * (1 - f) + at(i + 1, j + 1) * f
    return top * (1 - g) + bottom * g


def layered(u: float, v: float, cells: int, seed: int) -> float:
    return sum(noise(u, v, cells << n, seed + n) * weight for n, weight in enumerate((0.54, 0.29, 0.17)))


def noise_texture(size: int) -> bytes:
    pixels = bytearray()
    for y in range(size):
        for x in range(size):
            u, v = x / size, y / size
            pixels += bytes(round(255 * layered(u, v, cells, seed)) for cells, seed in ((4, 1), (12, 11), (6, 21)))
    return png(size, size, 3, bytes(pixels))


def ramp_texture(width: int) -> bytes:
    stops = [(0.0, (18, 4, 2)), (0.35, (168, 38, 8)), (0.7, (255, 142, 40)), (1.0, (255, 236, 190))]
    row = bytearray()
    for x in range(width):
        at = x / (width - 1)
        (a, left), (b, right) = next(pair for pair in pairwise(stops) if at <= pair[1][0])
        k = (at - a) / (b - a)
        row += bytes(round(p + (q - p) * k) for p, q in zip(left, right, strict=True))
    return png(width, 4, 3, bytes(row) * 4)


def dome_mesh(name: str, radius: float, height: float, sides: int, rings: int) -> bytes:
    """Half a ball that looks up, in the axes of GLB: metres, +Y up. Of one ring and no height it is a flat disc."""
    around = [2 * math.pi * i / sides for i in range(sides)]
    slopes = [(math.sin(math.pi / 2 * r / rings), math.cos(math.pi / 2 * r / rings)) for r in range(1, rings + 1)]
    places = [(0.0, 0.0, 1.0)] + [(math.cos(a) * far, math.sin(a) * far, up) for far, up in slopes for a in around]
    lean = height / radius
    position = b"".join(struct.pack("<3f", x * radius, up * height, z * radius) for x, z, up in places)
    normals = [(x * lean + 0.0, up if height else 1, z * lean + 0.0) for x, z, up in places]  # no negative zero
    normal = b"".join(struct.pack("<3f", *(part / math.hypot(*n) for part in n)) for n in normals)
    uv = b"".join(struct.pack("<2f", x / 2 + 0.5, z / 2 + 0.5) for x, z, _ in places)
    corners = [(0, (i + 1) % sides + 1, i + 1) for i in range(sides)]
    for inner in range(1, 1 + (rings - 1) * sides, sides):
        for i in range(sides):
            a, b = inner + i, inner + (i + 1) % sides
            corners += [(a, b, b + sides), (a, b + sides, a + sides)]
    index = b"".join(struct.pack("<3H", *corner) for corner in corners)
    parts = [(position, 34962), (normal, 34962), (uv, 34962), (index, 34963)]
    views, offset = [], 0
    for data, target in parts:
        views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(data), "target": target})
        offset += len(data)
    count = len(places)
    document = {
        "asset": {"version": "2.0", "generator": "UzVFX tests/fixtures/brazier_assets.py"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": name}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2}, "indices": 3}]}],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": count,
                "type": "VEC3",
                "min": [-radius, 0, -radius],
                "max": [radius, height, radius],
            },
            {"bufferView": 1, "componentType": 5126, "count": count, "type": "VEC3"},
            {"bufferView": 2, "componentType": 5126, "count": count, "type": "VEC2"},
            {"bufferView": 3, "componentType": 5123, "count": len(corners) * 3, "type": "SCALAR"},
        ],
        "bufferViews": views,
        "buffers": [{"byteLength": offset}],
    }
    text = json.dumps(document, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    binary = b"".join(data for data, _ in parts)
    binary += b"\0" * (-len(binary) % 4)
    body = struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(binary), b"BIN\0") + binary
    return struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body


def main() -> None:
    files = {
        "textures/noise.png": noise_texture(128),
        "textures/fire_ramp.png": ramp_texture(256),
        "models/coal_bed.glb": dome_mesh("coal_bed", 0.3, 0, 24, 1),
    }
    for layer in sorted((FOLDER / "shaders").glob("*.hlsl")) or sorted(LAYERS.glob("*.hlsl")):
        if layer.name != "layer.hlsl":
            files[f"shaders/{layer.name}"] = (LAYERS / layer.name).read_bytes().replace(b"\r\n", b"\n")
    for name, data in files.items():
        path = FOLDER / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


if __name__ == "__main__":
    main()
