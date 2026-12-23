"""Inside Unreal, in the whole editor: makes the master materials of a plan that the project does not have yet.

The job has "folder" and "masters". A master is one Custom node with the layers of the effect. The commandlet has no GPU
to compile for, so this runs with one. What does not compile is not saved, and its errors are in the answer.
"""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

import unreal
from job import Json, main_over_frames

EDIT = unreal.MaterialEditingLibrary
ASSETS = unreal.EditorAssetLibrary
USAGES = ("NIAGARA_SPRITES", "NIAGARA_RIBBONS", "NIAGARA_MESH_PARTICLES")
BOX = {"box_pixel": "WorldPosition", "box_camera": "CameraPositionWS"}  # in the box of a decal
WHITE = {
    True: "/Engine/EngineResources/WhiteSquareTexture",
    False: "/Engine/EngineMaterials/WeightMapPlaceholderTexture",
}


def node_of(material: Any, entry: Json, y: int) -> tuple[Any, str]:
    """The node that gives an input of the Custom node, and which of its outputs."""

    def make(name: str, output: str = "", **properties: Any) -> tuple[Any, str]:
        node = EDIT.create_material_expression(material, getattr(unreal, f"MaterialExpression{name}"), -600, y)
        for key, value in properties.items():
            node.set_editor_property(key, value)
        return node, output

    kind = entry["is"]
    if kind == "dynamic":
        return make("DynamicParameter", "RGBA", parameter_index=entry["index"], param_names=entry["names"])
    if kind == "number":
        return make("VectorParameter", "RGBA", parameter_name=entry["name"])
    if kind == "texture":
        types = unreal.MaterialSamplerType
        sampler = types.SAMPLERTYPE_COLOR if entry["srgb"] else types.SAMPLERTYPE_LINEAR_COLOR
        white = ASSETS.load_asset(WHITE[entry["srgb"]])
        return make("TextureObjectParameter", parameter_name=entry["name"], texture=white, sampler_type=sampler)
    plain = {
        "uv": ("TextureCoordinate", ""),
        "age": ("ParticleRelativeTime", ""),
        "random": ("ParticleRandom", ""),
        "color": ("ParticleColor", ""),
        "opacity": ("ParticleColor", "A"),
        "view_depth": ("PixelDepth", ""),
        "scene_depth": ("SceneDepth", ""),
        "normal": ("PixelNormalWS", ""),
        "view": ("CameraVectorWS", ""),
    }
    if kind == "uv1":
        return make("TextureCoordinate", coordinate_index=1)
    if kind in BOX:
        place, _ = make(BOX[kind])
        spaces = unreal.MaterialPositionTransformSource
        to_box = {"transform_source_type": spaces.TRANSFORMPOSSOURCE_WORLD}
        node, output = make("TransformPosition", transform_type=spaces.TRANSFORMPOSSOURCE_INSTANCE, **to_box)
        if not EDIT.connect_material_expressions(place, "", node, ""):
            raise RuntimeError(f"{kind} is not connected")
        return node, output
    return make(*plain[kind])


def make_master(path: str, recipe: Json) -> Any:
    folder, name = path.rsplit("/", 1)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    material = tools.create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew())
    blend = {
        "Opaque": "OPAQUE",
        "Masked": "MASKED",
        "Translucent": "TRANSLUCENT",
        "Additive": "ADDITIVE",
        "AlphaComposite": "ALPHA_COMPOSITE",
    }[recipe["blend"]]
    shading = unreal.MaterialShadingModel
    material.set_editor_properties(
        {
            "blend_mode": getattr(unreal.BlendMode, f"BLEND_{blend}"),
            "shading_model": shading.MSM_DEFAULT_LIT if recipe["lit"] else shading.MSM_UNLIT,
            "two_sided": recipe["two_sided"] and not recipe["decal"],
            "disable_depth_test": recipe["decal"],  # what is before the far walls of its box is what it lies on
        }
    )
    for usage in USAGES:
        EDIT.set_base_material_usage(material, getattr(unreal.MaterialUsage, f"MATUSAGE_{usage}"))
    custom = EDIT.create_material_expression(material, unreal.MaterialExpressionCustom, -300, 0)
    inputs = []
    for entry in recipe["inputs"]:
        given = unreal.CustomInput()
        given.set_editor_property("input_name", entry["name"])
        inputs.append(given)
    custom.set_editor_properties(
        {"code": recipe["code"], "output_type": unreal.CustomMaterialOutputType.CMOT_FLOAT4, "inputs": inputs}
    )
    for place, entry in enumerate(recipe["inputs"]):
        node, output = node_of(material, entry, place * 100)
        if not EDIT.connect_material_expressions(node, output, custom, entry["name"]):
            known = [str(known) for known in EDIT.get_material_expression_output_names(node)]
            raise RuntimeError(f"{name}: {entry['name']} is not connected to {output!r}, one of {known}")

    def give(target: str, **channels: bool) -> None:
        every = {"r": False, "g": False, "b": False, "a": False}
        mask = EDIT.create_material_expression(material, unreal.MaterialExpressionComponentMask, -100, 0)
        mask.set_editor_properties({**every, **channels})
        joined = EDIT.connect_material_expressions(custom, "", mask, "")
        if not joined or not EDIT.connect_material_property(mask, "", getattr(unreal.MaterialProperty, f"MP_{target}")):
            raise RuntimeError(f"{name}: {target} is not connected")

    if recipe["distorts"]:
        material.set_editor_property("refraction_method", unreal.RefractionMode.RM_2D_OFFSET)
        give("REFRACTION", r=True, g=True)
        nothing = EDIT.create_material_expression(material, unreal.MaterialExpressionConstant, -100, 200)
        EDIT.connect_material_property(nothing, "", unreal.MaterialProperty.MP_OPACITY)
    else:
        give("BASE_COLOR" if recipe["lit"] else "EMISSIVE_COLOR", r=True, g=True, b=True)
        if recipe["lit"]:
            # Only the colour of the surface, as our renderer has it. What can be seen through has no side to the light.
            modes = unreal.TranslucencyLightingMode
            material.set_editor_property("translucency_lighting_mode", modes.TLM_VOLUMETRIC_NON_DIRECTIONAL)
            for value, target in ((0, "SPECULAR"), (1, "ROUGHNESS")):
                node = EDIT.create_material_expression(material, unreal.MaterialExpressionConstant, -100, 100)
                node.set_editor_property("r", value)
                EDIT.connect_material_property(node, "", getattr(unreal.MaterialProperty, f"MP_{target}"))
        if recipe["blend"] != "Opaque":
            give("OPACITY_MASK" if recipe["blend"] == "Masked" else "OPACITY", a=True)
    return material


def run(job: Json) -> Generator[None, None, Json]:
    answers = []
    for recipe in job["masters"]:
        path = f"{job['folder']}/{recipe['name']}"
        material = make_master(path, recipe)
        errors = [str(error) for error in EDIT.recompile_material(material)]  # waits for the compiler
        answers.append({"name": recipe["name"], "errors": errors})
        if not errors:
            ASSETS.save_loaded_asset(material, False)
        yield
    return {"masters": answers}


main_over_frames(run)
