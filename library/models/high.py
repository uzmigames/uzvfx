"""From the picture to the high, with TRELLIS.2 on this computer. It costs nothing but time on the graphics card.

    UZVFX_ASSETS3D=<folder> python -B -m library.models.high [name ...]    zig-out/models/<name>-trellis.glb

The generator is a tool of Assets3D as it stands. It refuses to start beside another one; ask the sessions that work
there first. What is there is not made again: delete it first.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from library.models.picture import HERE, assets3d
from library.models.pieces import PIECES

WORK = HERE.parents[1] / "zig-out" / "models"


def main(names: list[str]) -> int:
    tools = assets3d()
    todo = [name for name in names or PIECES if not (WORK / f"{name}-trellis.glb").exists()]
    if not todo:
        return 0
    WORK.mkdir(parents=True, exist_ok=True)
    python, script = tools / "Tools/local3d/venv/Scripts/python.exe", tools / "Pipeline/generation/local3d/local3d.py"
    argv: list[str | Path] = [python, script, "--out", WORK, *(HERE / f"{name}.jpg" for name in todo)]
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    quiet = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
    # Without a window a program has no place to write, unless it is given one.
    said, both = sys.stdout, subprocess.STDOUT
    return subprocess.run(argv, env=env, creationflags=quiet, check=False, stdout=said, stderr=both).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
