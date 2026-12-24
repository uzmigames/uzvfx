"""The map of Niagara in docs/analysis/niagara-coverage: every module of the engine is in it once, with a decision."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[1]
CATALOGUE = REPOSITORY / "targets" / "niagara" / "catalogue" / "ue-5.9.json"
MAP = REPOSITORY / "docs" / "analysis" / "niagara-coverage" / "evidence" / "modules.json"


def test_every_module_of_niagara_has_one_decision() -> None:
    groups = json.loads(MAP.read_text(encoding="utf-8"))["groups"]
    mapped = Counter(module for group in groups for module in group["modules"])
    paths = json.loads(CATALOGUE.read_text(encoding="utf-8"))["modules"]
    there = {path.removeprefix("/Niagara/").removeprefix("Modules/") for path in paths}
    assert not there - set(mapped), "not in the map"
    assert not set(mapped) - there, "not in Niagara"
    assert not [module for module, times in mapped.items() if times > 1], "more than once"
    totals = Counter({state: 0 for state in ("have", "planned", "left out")})
    for group in groups:
        totals[group["state"]] += len(group["modules"])
        assert group["by"] and group["note"]
        assert ("task" in group) == (group["state"] == "planned"), group["by"]
    assert len(totals) == 3, "a state that does not exist"
    print(dict(totals), len(there))
