"""Probe: frames of a Niagara system rendered without a window (commandlet with the GPU, -RenderOffscreen)."""
import json
import os
import time
import unreal

SAVED = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_saved_dir())
rows = []
for asset in os.environ["UZVFX_ASSETS"].split(","):
    system, t = unreal.load_asset(asset), time.time()
    name = asset.rsplit(".", 1)[-1]
    seq = unreal.NiagaraBakerFunctionLibrary.preview_niagara_system(
        system, 0.0, float(os.environ.get("UZVFX_SECONDS", "1")), 8, unreal.NiagaraSystemPreviewView.THREE_QUARTER, 256, os.path.join(SAVED, "preview", name))
    row = {"asset": asset, "seconds": round(time.time() - t, 2), "ok": seq.get_editor_property("succeeded"),
           "errors": [str(e) for e in seq.errors], "warnings": [str(w) for w in seq.warnings],
           "bounds_extent_cm": [round(v, 1) for v in seq.bounds_extent.to_tuple()],
           "frames": [[round(f.time_seconds, 3), round(f.coverage, 4), round(f.mean_luminance, 4)] for f in seq.frames]}
    rows.append(row)
    unreal.log("UZVFX preview " + json.dumps(row))
with open(os.path.join(SAVED, "preview.json"), "w", encoding="utf8") as f:
    json.dump(rows, f, indent=1)
