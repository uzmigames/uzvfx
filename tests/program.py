"""Runs uzvfx.exe for the tests. `zig build gate` builds it first."""

from __future__ import annotations

import json
import struct
import subprocess
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "zig-out" / "bin" / "uzvfx.exe"
BRAZIER = ROOT / "tests" / "fixtures" / "brazier"


def run(*arguments: str | Path, timeout: float = 120) -> subprocess.CompletedProcess[str]:
    command = [str(PROGRAM), *map(str, arguments)]
    return subprocess.run(command, capture_output=True, encoding="utf-8", timeout=timeout, check=False)


def report(*arguments: str | Path, status: int = 0) -> dict[str, Any]:
    """The JSON report of an operation that must end with this exit status."""
    result = run(*arguments)
    assert result.returncode == status, result.stdout + result.stderr
    content: dict[str, Any] = json.loads(result.stdout)
    assert content["passed"] == (status == 0) and content["operation"] == arguments[0]
    return content


def change(folder: Path, name: str, edit: Callable[[Any], Any]) -> None:
    """Edits a JSON file of an effect."""
    document = json.loads((folder / name).read_bytes())
    edit(document)
    (folder / name).write_text(json.dumps(document), encoding="utf-8")


class Picture:
    """An 8-bit PNG that uzvfx wrote."""

    def __init__(self, path: Path) -> None:
        data = path.read_bytes()
        assert data.startswith(b"\x89PNG\r\n\x1a\n") and data[24] == 8
        self.width, self.height = struct.unpack(">II", data[16:24])
        self.channels = {0: 1, 2: 3, 6: 4}[data[25]]
        packed, at = b"", 8
        while at < len(data):
            size, kind = struct.unpack(">I4s", data[at : at + 8])
            packed += data[at + 8 : at + 8 + size] if kind == b"IDAT" else b""
            at += size + 12
        lines, row = zlib.decompress(packed), self.width * self.channels
        self.rows = [bytearray(row)]
        for y in range(self.height):
            line = lines[y * (row + 1) : (y + 1) * (row + 1)]
            assert line[0] == 2, "uzvfx writes every row as the difference from the one above"
            self.rows.append(bytearray((a + b) & 255 for a, b in zip(line[1:], self.rows[-1], strict=True)))
        del self.rows[0]

    def at(self, x: float, y: float) -> tuple[int, ...]:
        """The pixel at a place from 0 to 1, from the upper left corner."""
        column, row = int(x * self.width) * self.channels, int(y * self.height)
        return tuple(self.rows[row][column : column + self.channels])
