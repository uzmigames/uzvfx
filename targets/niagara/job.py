"""Inside Unreal: reads the job, runs one function, writes the answer.

Also the only door to Epic's experimental toolset.
"""

from __future__ import annotations

import json
import os
import traceback
from collections.abc import Callable, Generator
from pathlib import Path
from typing import Any

import unreal
from plan import Json, ref

__all__ = ["Json", "ToolError", "call", "main", "main_over_frames", "ref"]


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


def read_job() -> Json:
    job: Json = json.loads(Path(os.environ["UZVFX_JOB"]).read_text("utf8"))
    return job


def write_answer(job: Json, answer: Json) -> None:
    if answer["error"]:
        unreal.log_error(answer["error"])
    Path(job["out"]).write_text(json.dumps(answer, indent=1, sort_keys=True), "utf8")


def main(action: Callable[[Json], Json]) -> None:
    job = read_job()
    try:
        answer = {"error": None, **action(job)}
    except Exception:
        answer = {"error": traceback.format_exc()}
    write_answer(job, answer)


def main_over_frames(action: Callable[[Json], Generator[None, None, Json]]) -> None:
    """For the whole editor (`gpu` of host.run): one step of `action` for each frame, because compiles and the GPU only
    get on between two frames. Then the editor closes."""
    job = read_job()
    steps = action(job)

    def step(_: float) -> None:
        try:
            next(steps)
            return
        except StopIteration as end:
            answer = {"error": None, **end.value}
        except Exception:
            answer = {"error": traceback.format_exc()}
        unreal.unregister_slate_post_tick_callback(handle)
        write_answer(job, answer)
        unreal.SystemLibrary.quit_editor()

    handle = unreal.register_slate_post_tick_callback(step)
