"""Makes the samples: from the short sources of library/samples to folders and .uzvc files.

    python -B -m library.build [name ...] [--out zig-out/library]

Every effect takes the layers, textures and meshes that it names, and nothing else. The textures come from
`uzvfx generate` and are kept in <out>/textures by the hash of their source, so that only a changed one is made again.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from library.kit import (
    CARRIERS,
    CHANNELS,
    LIGHT,
    RELIEF,
    RELIEF_CHANNELS,
    SHEETS,
    SKIN,
    SKIN_CHANNELS,
    STAGES,
    TILING,
    Json,
    Sample,
)
from library.meshes import MESHES

LIBRARY = Path(__file__).resolve().parent
REPOSITORY = LIBRARY.parent
SIMULATOR = ("shaders/generate/fluid.hlsl", "src/generate/simulate.cpp")
PAINTER = ("src/generate/generate.cpp",)
PROGRAM = REPOSITORY / "zig-out" / "bin" / "uzvfx.exe"
CONVENTIONS = {"length": "cm", "time": "s", "angle": "deg", "up": "+Z", "forward": "+X", "handedness": "left"}


def names() -> list[str]:
    return sorted(file.stem.replace("_", "-") for file in (LIBRARY / "samples").glob("[a-z]*.py"))


def load(name: str) -> Sample:
    made = importlib.import_module(f"library.samples.{name.replace('-', '_')}").SAMPLE
    assert isinstance(made, Sample)
    return made


def program(*arguments: str | Path) -> Json:
    done = subprocess.run([PROGRAM, *arguments], capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        raise SystemExit(f"uzvfx {' '.join(map(str, arguments))}\n{done.stdout}{done.stderr}")
    report: Json = json.loads(done.stdout)
    return report


def named(value: Any, key: str) -> Iterator[str]:
    """Everything that `value` names under `key`, at any depth."""
    if isinstance(value, dict):
        for k, v in value.items():
            if k == key and isinstance(v, str):
                yield v
            yield from named(v, key)
    elif isinstance(value, list):
        for v in value:
            yield from named(v, key)


def layer(name: str, text: str) -> Json:
    """The entry of a layer in the manifest, from its own function (shaders/layers/layer.hlsl)."""
    found = re.search(r"^void (\w+)\(inout Layer l(.*?)\) \{", text, re.MULTILINE | re.DOTALL)
    assert found, name
    inputs: list[Json] = []
    for part in filter(None, (p.strip() for p in found[2].split(","))):
        kind, argument = part.split()
        if argument.endswith("_sampler"):
            continue
        if argument.endswith(("_channel", "_sheet")):
            last = inputs[-1]["type"]
            inputs[-1]["type"] = (
                "channel" if argument.endswith("_channel") else "flipbook" if last == "channel" else "book"
            )
            continue
        inputs.append({"name": argument, "type": "texture" if kind == "Texture2D" else kind})
    own = {"license": "own", "source": f"shaders/layers/{name}.hlsl", "tool": "uzvfx"}
    entry = {"id": f"layer.{name}", "kind": "layer", "file": f"shaders/{name}.hlsl", "function": found[1]}
    return {**entry, "stage": STAGES[name], "layer_version": 1, "inputs": inputs, "origin": own}


def of_model(name: str) -> Json:
    return {"license": "own", "source": f"library/models/{name}.jpg", "tool": "TRELLIS.2 and library/models/low.py"}


def texture(name: str, out: Path) -> tuple[Json, bytes]:
    if name.endswith(RELIEF):
        piece = name.removesuffix(RELIEF)
        entry: Json = {"id": name, "kind": "texture", "file": f"textures/{name}.png", "color_space": "linear"}
        data = (LIBRARY / "models" / f"{piece}.png").read_bytes()
        return {**entry, "channels": RELIEF_CHANNELS, "tiling": False, "origin": of_model(piece)}, data
    if name.endswith(SKIN):
        piece = name.removesuffix(SKIN)
        repeats = not (LIBRARY / "models" / f"{piece}.glb").exists()
        origin = {"license": "own", "source": "library/models/surfaces", "tool": "Codex and library/models/skin.py"}
        entry = {"id": name, "kind": "texture", "file": f"textures/{name}.png", "color_space": "srgb"}
        data = (LIBRARY / "models" / f"{name}.png").read_bytes()
        return {**entry, "channels": SKIN_CHANNELS, "tiling": repeats, "origin": origin}, data
    source = LIBRARY / "textures" / f"{name}.json"
    beside = "" if source.exists() else LIGHT
    source = source.with_stem(name.removesuffix(beside))
    text = source.read_bytes().replace(b"\r\n", b"\n")
    made = json.loads(text)
    # Another program makes other pictures. The two sheets of one simulation come from the same run.
    maker = b"".join((REPOSITORY / file).read_bytes() for file in (SIMULATOR if "simulation" in made else PAINTER))
    picture = out / "textures" / f"{source.stem}-{hashlib.sha256(text + maker).hexdigest()[:12]}.png"
    if not picture.exists():
        picture.parent.mkdir(parents=True, exist_ok=True)
        program("generate", source, "--out", picture)
    if simulation := made.get("simulation"):
        return sheet(name, source.stem, simulation, beside), picture.with_stem(picture.stem + beside).read_bytes()
    ramp = "ramp" in made
    entry = {
        "id": name,
        "kind": "texture",
        "file": f"textures/{name}.png",
        "color_space": "srgb" if ramp else "linear",
        "channels": {"r": "red", "g": "green", "b": "blue"} if ramp else CHANNELS[name],
        "tiling": name in TILING,
        "origin": {"license": "own", "source": f"library/textures/{name}.json", "tool": "uzvfx"},
    }
    if frames := made.get("sheet"):
        count = frames["columns"] * frames["rows"]
        grid = {"columns": frames["columns"], "rows": frames["rows"], "frames": count}
        entry |= {"kind": "flipbook", **grid, "fps": frames.get("fps", 24), "loop": True}
        del entry["tiling"]
    return entry, picture.read_bytes()


def sheet(name: str, source: str, simulation: Json, beside: str) -> Json:
    """The entry of one of the two sheets of a simulation. It plays in the time that it was simulated in."""
    columns, rows = simulation.get("columns", 8), simulation.get("rows", 8)
    loop = simulation.get("overlap", 0) > 0
    return {
        "id": name,
        "kind": "flipbook",
        "file": f"textures/{name}.png",
        "color_space": "linear",
        "channels": SHEETS[beside],
        "columns": columns,
        "rows": rows,
        "frames": columns * rows,
        "fps": round((columns * rows - (not loop)) / simulation["seconds"], 4),
        "loop": loop,
        "origin": {"license": "own", "source": f"library/textures/{source}.json", "tool": "uzvfx"},
    }


def build(name: str, out: Path) -> Path:
    sample, folder = load(name), out / name
    files: dict[str, bytes] = {}
    assets: list[Json] = []

    def add(entry: Json, data: bytes) -> None:
        files[entry["file"]] = data
        assets.append({**entry, "sha256": hashlib.sha256(data).hexdigest()})

    for used in sorted(set(named(sample.effect, "layer"))):
        short = used.removeprefix("layer.")
        code = (REPOSITORY / "shaders" / "layers" / f"{short}.hlsl").read_bytes().replace(b"\r\n", b"\n")
        add(layer(short, code.decode()), code)
    for used in sorted(set(named(sample.effect, "texture"))):
        add(*texture(used, out))
    for used in sorted(set(named(sample.effect, "mesh"))):
        model = LIBRARY / "models" / f"{used}.glb"
        own = {"license": "own", "source": "library/meshes.py", "tool": "python"}
        origin, data = (of_model(used), model.read_bytes()) if model.exists() else (own, MESHES[used]())
        carrier = {"carrier": True} if used in CARRIERS else {}
        add({"id": used, "kind": "mesh", "file": f"models/{used}.glb", **carrier, "origin": origin}, data)
    manifest = {
        "format": "uzvc",
        "version": 1,
        "id": f"{sample.category.lower()}/{name}",
        "name": sample.name,
        "category": sample.category,
        **({"group": sample.group} if sample.group else {}),
        "tags": sample.tags,
        "importance": sample.importance,
        "conventions": {**CONVENTIONS, "color": "linear-rec709"},
        "assets": assets,
    }
    for file, value in (("manifest.json", manifest), ("effect.json", sample.effect)):
        files[file] = (json.dumps(value, indent=1) + "\n").encode()
    for old in sorted(folder.rglob("*")):
        if old.is_file() and old.relative_to(folder).as_posix() not in files:
            old.unlink()  # of an earlier build
    for file, data in files.items():
        path = folder / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    package = out / f"{name}.uzvc"
    for warning in program("pack", folder, "--out", package).get("warnings", []):
        print(f"{name}: {warning}", file=sys.stderr)
    return package


def main() -> None:
    arguments = argparse.ArgumentParser(prog="library.build")
    arguments.add_argument("names", nargs="*", help="samples to make; all of them by default")
    arguments.add_argument("--out", type=Path, default=REPOSITORY / "zig-out" / "library")
    given = arguments.parse_args()
    for name in given.names or names():
        print(build(name, given.out))


if __name__ == "__main__":
    main()
