"""The catalogue on disk has what common effects need.

No Unreal: python -B -m unittest discover -s targets/niagara/tests
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from make_catalogue import text  # noqa: E402
from plan import resolve  # noqa: E402

FILE = HERE / "catalogue" / "ue-5.9.json"
# name → one stack where it must stand, and inputs that must be known with their type
MODULES: dict[str, tuple[str, list[str]]] = {
    "SpawnBurst_Instantaneous": ("EmitterUpdateScript", ["Spawn Count", "Spawn Time"]),
    "SpawnRate": ("EmitterUpdateScript", ["SpawnRate"]),
    "InitializeParticle": (
        "ParticleSpawnScript",
        ["Lifetime", "Lifetime Min", "Lifetime Max", "Color", "Uniform Sprite Size", "Sprite Rotation Angle"],
    ),
    "ShapeLocation": ("ParticleSpawnScript", ["Shape Primitive", "Sphere Radius"]),
    "AddVelocity": ("ParticleSpawnScript", ["Velocity"]),
    "GravityForce": ("ParticleUpdateScript", ["Gravity"]),
    "Drag": ("ParticleUpdateScript", ["Drag"]),
    "CurlNoiseForce": ("ParticleUpdateScript", ["Noise Strength", "Noise Frequency"]),
    "AccelerationForce": ("ParticleUpdateScript", ["Acceleration"]),
    "ScaleColor": ("ParticleUpdateScript", ["Scale Alpha", "Scale RGB"]),
    "ScaleSpriteSize": ("ParticleUpdateScript", ["Uniform Scale Factor"]),
    "ScaleMeshSize": ("ParticleUpdateScript", ["Scale Factor"]),
    "SpriteRotationRate": ("ParticleUpdateScript", ["Rotation Rate"]),
    "SubUVAnimation": ("ParticleUpdateScript", ["SubUV Animation Mode", "Start Frame Offset", "SubUV Lookup Index"]),
    "DynamicMaterialParameters": (
        "ParticleUpdateScript",
        ["Write Parameter Index 0", "Index 0 Param 1", "Index 1 Param 4"],
    ),
    "SolveForcesAndVelocity": ("ParticleUpdateScript", []),
    "Collision": ("ParticleUpdateScript", ["Collision Enabled", "Restitution", "Friction"]),
}
DYNAMIC_INPUTS = {
    "FloatFromCurve": ("/Script/Niagara.NiagaraFloat", ["FloatCurve", "CurveIndex"]),
    "ColorFromCurve": ("/Script/CoreUObject.LinearColor", ["ColorCurve", "CurveIndex"]),
    "RandomRangeFloat": ("/Script/Niagara.NiagaraFloat", ["Minimum", "Maximum"]),
    "RandomRangeVector": ("/Script/CoreUObject.Vector3f", ["Minimum", "Maximum"]),
    "RandomRangeLinearColor": ("/Script/CoreUObject.LinearColor", ["Minimum", "Maximum"]),
}


class Catalogue(unittest.TestCase):
    raw: str
    catalogue: dict[str, Any]

    @classmethod
    def setUpClass(cls) -> None:
        cls.raw = FILE.read_text("utf8")
        cls.catalogue = json.loads(cls.raw)

    def test_modules_of_common_effects(self) -> None:
        for name, (stack, inputs) in MODULES.items():
            with self.subTest(name):
                module = self.catalogue["modules"][resolve(self.catalogue, "modules", name)]
                self.assertIn(stack, module["stacks"])
                known = {i["name"]: i for i in module["inputs"]}
                for wanted in inputs:
                    self.assertTrue(known[wanted]["type"], wanted)
                    self.assertIn("default", known[wanted], wanted)

    def test_dynamic_inputs_of_common_effects(self) -> None:
        for name, (feeds, inputs) in DYNAMIC_INPUTS.items():
            with self.subTest(name):
                script = self.catalogue["dynamic_inputs"][resolve(self.catalogue, "dynamic_inputs", name)]
                self.assertIn(feeds, script["fits"])
                self.assertLessEqual(set(inputs), {i["name"] for i in script["inputs"]})

    def test_an_input_that_is_not_in_use_says_what_enables_it(self) -> None:
        module = self.catalogue["modules"][resolve(self.catalogue, "modules", "InitializeParticle")]
        minimum = next(i for i in module["inputs"] if i["name"] == "Lifetime Min")
        self.assertFalse(minimum["writable"])
        self.assertEqual([step["input"] for step in minimum["writable_after"]], ["Lifetime Mode"])

    def test_collision_on_the_gpu_is_known(self) -> None:
        module = self.catalogue["modules"][resolve(self.catalogue, "modules", "Collision")]
        kind = next(i for i in module["inputs"] if i["name"] == "GPU Collision Type")
        self.assertTrue(kind["gpu_only"])
        self.assertIn("default", kind)

    def test_every_enum_of_a_default_is_listed(self) -> None:
        for section in ("modules", "dynamic_inputs"):
            for path, script in self.catalogue[section].items():
                for entry in script["inputs"]:
                    if isinstance(entry.get("default"), dict) and "enum" in entry["default"]:
                        names = [v["name"].rsplit("::", 1)[-1] for v in self.catalogue["enums"][entry["type"]]]
                        self.assertIn(entry["default"]["enum"].rsplit("::", 1)[-1], names, f"{path}: {entry['name']}")

    def test_names_are_resolved_or_refused(self) -> None:
        with self.assertRaises(LookupError):
            resolve(
                self.catalogue, "dynamic_inputs", "UniformRangedFloat"
            )  # hidden since RandomRangeFloat took its place
        with self.assertRaises(LookupError):
            resolve(self.catalogue, "modules", "NoSuchModule")

    def test_the_file_is_in_its_canonical_form(self) -> None:
        self.assertEqual(self.raw, text(self.catalogue))


if __name__ == "__main__":
    unittest.main()
