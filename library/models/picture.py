"""The pictures of the pieces, by GPT through the image router of this computer.

    UZVFX_ASSETS3D=<folder> python -B -m library.models.picture [name ...]

A picture that is there is not made again: delete it first.
"""

from __future__ import annotations

import base64
import concurrent.futures as cf
import io
import json
import os
import sys
import time
from pathlib import Path

from PIL import Image

from library.models.pieces import BODY, HEAD, PIECES

HERE = Path(__file__).resolve().parent


def assets3d() -> Path:
    place = os.environ.get("UZVFX_ASSETS3D")
    if not place or not (Path(place) / "Pipeline" / "generation" / "local3d" / "local3d.py").is_file():
        raise SystemExit("UZVFX_ASSETS3D must name the folder of the project Assets3D, whose generator is used")
    return Path(place).resolve()


def order(name: str) -> str:
    import generators_3d as router  # type: ignore[import-not-found]  # of Assets3D; it reads its own key

    out, piece, start = HERE / f"{name}.jpg", PIECES[name], time.time()
    settings = {"n": 1, "size": router.SIZES[piece.aspect], "quality": "high", "background": "opaque"}
    words = (BODY if piece.alive else HEAD).format(what=piece.what)
    body = {**settings, "output_format": "png", "model": router.GPT_IMAGE, "prompt": words}
    head = {"Authorization": f"Bearer {router.key('NINEROUTER_API_KEY')}", "Content-Type": "application/json"}
    url = router.key("NINEROUTER_BASE_URL").rstrip("/") + "/images/generations"
    answer = router.http("POST", url, head, json.dumps(body).encode(), timeout=600)
    packed = ((answer.get("data") if isinstance(answer, dict) else None) or [{}])[0].get("b64_json")
    if not packed:
        return f"FAILED {name}: no picture came back"
    Image.open(io.BytesIO(base64.b64decode(packed))).convert("RGB").save(out, quality=92, subsampling=0)
    return f"{name} {time.time() - start:.0f} s"


def main(names: list[str]) -> int:
    sys.path.insert(0, str(assets3d() / "Pipeline" / "generation"))
    todo = [name for name in names or PIECES if not (HERE / f"{name}.jpg").exists()]
    failed = False
    with cf.ThreadPoolExecutor(5) as pool:
        for job in cf.as_completed({pool.submit(order, name): name for name in todo}):
            try:
                line = job.result()
            except (SystemExit, OSError) as error:
                line = f"FAILED: {str(error)[:300]}"
            failed |= line.startswith("FAILED")
            print(line, flush=True)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
