"""Writes catalogue/ue-<version>.json, the Niagara modules that this engine offers. Host side.

    python -B targets/niagara/make_catalogue.py PROJECT.uproject           scan and write
    python -B targets/niagara/make_catalogue.py PROJECT.uproject --check   scan and compare: exit code 2 if it changed

The exporter finds a module by name with `resolve`, never by a path of its own. Two scans of one engine give the same
bytes.

    modules         path → name, exposed, stacks where it may stand, inputs
    dynamic_inputs  path → name, exposed, types that it can feed ("fits"), inputs
    renderers       class → properties, each as a JSON schema that the toolset wrote
    enums           path → names (what Unreal stores) and labels (what a person reads)

exposed: false marks what Epic hides or calls deprecated: never put it into a stack, one of them kills the editor.
An input without "default" has none that the toolset can express. With "writable": false Unreal refuses a value for it
until the options in "writable_after" are set, in that order, and with "gpu_only" on a GPU emitter only; without
"writable_after" the scan found no way ("gated_by" names the inputs that the asset itself gives as condition). An input
without "writable" was read from the asset alone.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import host

CATALOGUE = Path(__file__).resolve().parent / "catalogue"


def resolve(catalogue: dict[str, Any], section: str, name: str) -> str:
    """The path of the one exposed script with this name.

    Names are not unique: Epic keeps old versions beside the new ones.
    """
    found: list[str] = [
        path for path, script in catalogue[section].items() if script["name"] == name and script["exposed"]
    ]
    if len(found) != 1:
        raise LookupError(f"{section}: {len(found)} exposed scripts are named {name!r}: {found}")
    return found[0]


def line(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def text(catalogue: dict[str, Any]) -> str:
    """JSON with one line per input, so that the difference between two engines can be read."""
    parts = [f'"engine": {line(catalogue["engine"])}']
    for section in ("modules", "dynamic_inputs"):
        scripts = []
        for path, script in sorted(catalogue[section].items()):
            head = line({k: v for k, v in script.items() if k != "inputs"})[1:-1]
            inputs = ",\n".join("   " + line(i) for i in script["inputs"])
            scripts.append(f'  {line(path)}: {{{head}, "inputs": [' + (f"\n{inputs}\n  ]}}" if inputs else "]}"))
        parts.append(f'"{section}": {{\n' + ",\n".join(scripts) + "\n }")
    renderers = []
    for path, properties in sorted(catalogue["renderers"].items()):
        renderers.append(
            f"  {line(path)}: {{\n"
            + ",\n".join(f"   {line(k)}: {line(v)}" for k, v in sorted(properties.items()))
            + "\n  }"
        )
    parts.append('"renderers": {\n' + ",\n".join(renderers) + "\n }")
    parts.append(
        '"enums": {\n' + ",\n".join(f"  {line(k)}: {line(v)}" for k, v in sorted(catalogue["enums"].items())) + "\n }"
    )
    return "{\n " + ",\n ".join(parts) + "\n}\n"


def main() -> int:
    arguments = argparse.ArgumentParser(description="Catalogue of the Niagara modules of an engine")
    arguments.add_argument(
        "project", type=Path, help="any project with the NiagaraToolsets plugin; nothing is written to its Content"
    )
    arguments.add_argument(
        "--check", action="store_true", help="compare with the catalogue on disk instead of writing it"
    )
    chosen = arguments.parse_args()
    version = json.loads((host.ENGINE / "Engine/Build/Build.version").read_text("utf8"))
    result = host.run(
        chosen.project, Path(__file__).with_name("scan_modules.py"), "scan", {"root": "/Niagara"}, timeout=3600
    )
    if not result.ok or result.answer is None:
        last = [
            row.split("UZVFX ")[1]
            for row in result.log.read_text("utf8", "replace").splitlines()
            if "LogPython: UZVFX " in row
        ][-1:]
        print(
            f"scan failed at {last}, exit code {result.exit_code}: {(result.answer or {}).get('error')}\n"
            f"log: {result.log}",
            file=sys.stderr,
        )
        return 1
    engine = {
        "version": f"{version['MajorVersion']}.{version['MinorVersion']}.{version['PatchVersion']}",
        "changelist": version["Changelist"],
    }
    new = text({"engine": engine, **result.answer})
    file = CATALOGUE / f"ue-{version['MajorVersion']}.{version['MinorVersion']}.json"
    same = file.exists() and file.read_text("utf8") == new
    counts = ", ".join(f"{len(result.answer[s])} {s}" for s in ("modules", "dynamic_inputs", "renderers", "enums"))
    print(f"{counts} in {result.seconds} s; {'equal to' if same else 'different from'} {file.name}")
    for note in result.answer["notes"]:
        print("not read completely:", note)
    if chosen.check:
        return 0 if same else 2
    CATALOGUE.mkdir(exist_ok=True)
    file.write_text(new, "utf8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
