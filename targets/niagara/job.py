"""Inside Unreal: reads the job, runs one function, writes the answer.

Also the only door to Epic's experimental toolset.
"""

from __future__ import annotations

import json
import os
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

import unreal

Json = dict[str, Any]


class ToolError(RuntimeError):
    pass


def call(tool: str, **arguments: Any) -> Any:
    """One tool of NiagaraToolsets, by name such as "System.AddModule". A tool that reports an error raises."""
    toolset, function = tool.split(".")
    result = unreal.ToolsetRegistry.execute_tool(
        f"NiagaraToolsets.NiagaraToolset_{toolset}", function, json.dumps(arguments)
    )
    error, value = str(result.get_editor_property("error")), result.get_editor_property("value")
    if error:
        raise ToolError(f"{tool}: {error}")
    answer = json.loads(value) if value else None
    return answer.get("returnValue") if isinstance(answer, dict) else answer


def ref(path: str) -> Json:
    """An asset or class as the tools want it. "/Folder/Name" is completed to "/Folder/Name.Name"."""
    last = path.rsplit("/", 1)[-1]
    return {"refPath": path if "." in last else f"{path}.{last}"}


def main(action: Callable[[Json], Json]) -> None:
    job: Json = json.loads(Path(os.environ["UZVFX_JOB"]).read_text("utf8"))
    try:
        answer = {"error": None, **action(job)}
    except Exception:
        answer = {"error": traceback.format_exc()}
        unreal.log_error(answer["error"])
    Path(job["out"]).write_text(json.dumps(answer, indent=1, sort_keys=True), "utf8")
