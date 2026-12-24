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
USAGES = {
    False: ("NIAGARA_SPRITES", "NIAGARA_RIBBONS", "NIAGARA_MESH_PARTICLES"),
    True: ("SKELETAL_MESH", "MORPH_TARGETS", "CLOTHING"),  # over the mesh of a character
}
BOX = {"box_pixel": "WorldPosition", "box_camera": "CameraPositionWS"}  # in the box of a decal or a volume
# Where the picture on its floor runs, and up: in the world, and as long as the box is for one of its units.
BOX_WAYS = {"box_across": (0, 1, 0), "box_along": (-1, 0, 0), "box_up": (0, 0, 1)}
OWN = {"own_position": "PreSkinnedPosition", "own_normal": "PreSkinnedNormal"}  # of a mesh, as its file has it
WHITE = {
    True: "/Engine/EngineResources/WhiteSquareTexture",
    False: "/Engine/EngineMaterials/WeightMapPlaceholderTexture",
}


def node_of(material: Any, entry: Json, y: int, layers: Any) -> tuple[Any, str]:
    """The node that gives an input of the Custom node, and which of its outputs."""

    def make(name: str, output: str = "", **properties: Any) -> tuple[Any, str]:
        node = EDIT.create_material_expression(material, getattr(unreal, f"MaterialExpression{name}"), -600, y)
        for key, value in properties.items():
            node.set_editor_property(key, value)
        return node, output

    kind = entry["is"]
    if kind == "faces":
        return layers, kind
    if kind == "dynamic":
        return make("DynamicParameter", "RGBA", parameter_index=entry["index"], param_names=entry["names"])
    if kind == "number":
        return make("VectorParameter", "RGBA", parameter_name=entry.get("parameter", entry["name"]))
    if kind == "scalar":
        return make("ScalarParameter", parameter_name=entry["parameter"])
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
        "time": ("Time", ""),
        "vertex_normal": ("VertexNormalWS", ""),
        "view": ("CameraVectorWS", ""),
    }
    if kind == "from_camera":
        relative = unreal.WorldPositionIncludedOffsets.WPT_CAMERA_RELATIVE
        return make("WorldPosition", world_position_shader_offset=relative)
    if kind in OWN:
        # Only the vertex shader knows them.
        own, _ = make(OWN[kind])
        node, output = make("VertexInterpolator")
        if not EDIT.connect_material_expressions(own, "", node, ""):
            raise RuntimeError(f"{kind} is not connected")
        return node, output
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
    if kind in BOX_WAYS:
        way, _ = make("Constant3Vector", constant=unreal.LinearColor(*BOX_WAYS[kind], 0))
        sources, targets = unreal.MaterialVectorCoordTransformSource, unreal.MaterialVectorCoordTransform
        spaces = {"transform_source_type": sources.TRANSFORMSOURCE_INSTANCE, "transform_type": targets.TRANSFORM_WORLD}
        node, output = make("Transform", **spaces)
        if not EDIT.connect_material_expressions(way, "", node, ""):
            raise RuntimeError(f"{kind} is not connected")
        return node, output
    return make(*plain[kind])


def custom_node(
    material: Any,
    name: str,
    code: str,
    inputs: list[Json],
    output: Any,
    more: tuple[Json, ...] = (),
    layers: Any = None,
) -> Any:
    """`more` are its outputs beside the result, and `layers` is the node whose outputs it may take."""
    custom = EDIT.create_material_expression(material, unreal.MaterialExpressionCustom, -300, 0)
    given = []
    for entry in inputs:
        given.append(unreal.CustomInput())
        given[-1].set_editor_property("input_name", entry["name"])
    beside = []
    for entry in more:
        beside.append(unreal.CustomOutput())
        kind = getattr(unreal.CustomMaterialOutputType, f"CMOT_FLOAT{entry['numbers']}")
        beside[-1].set_editor_properties({"output_name": entry["name"], "output_type": kind})
    custom.set_editor_properties({"code": code, "output_type": output, "inputs": given, "additional_outputs": beside})
    for place, entry in enumerate(inputs):
        node, pin = node_of(material, entry, place * 100, layers)
        if not EDIT.connect_material_expressions(node, pin, custom, entry["name"]):
            known = [str(known) for known in EDIT.get_material_expression_output_names(node)]
            raise RuntimeError(f"{name}: {entry['name']} is not connected to {pin!r}, one of {known}")
    return custom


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
    lit = shading.MSM_SUBSURFACE if recipe["smoke"] else shading.MSM_DEFAULT_LIT
    material.set_editor_properties(
        {
            "blend_mode": getattr(unreal.BlendMode, f"BLEND_{blend}"),
            "shading_model": lit if recipe["lit"] else shading.MSM_UNLIT,
            "two_sided": recipe["volume"] or (recipe["two_sided"] and not recipe["decal"]),
            # What is before the far walls of its box is what a decal lies on, and what stands in a volume.
            "disable_depth_test": recipe["decal"] or recipe["volume"],
        }
    )
    for usage in USAGES["worn" in recipe]:
        EDIT.set_base_material_usage(material, getattr(unreal.MaterialUsage, f"MATUSAGE_{usage}"))
    kinds = unreal.CustomMaterialOutputType
    more = tuple(recipe["outputs"])
    custom = custom_node(material, name, recipe["code"], recipe["inputs"], kinds.CMOT_FLOAT4, more)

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
        color = "SUBSURFACE_COLOR" if recipe["smoke"] else "BASE_COLOR" if recipe["lit"] else "EMISSIVE_COLOR"
        give(color, r=True, g=True, b=True)
        if recipe["lit"]:
            # Each light at each pixel. The cheaper modes keep the light in blocks of about 75 cm at the distance of a
            # camera from above, where that of a small fire is lost.
            modes = unreal.TranslucencyLightingMode
            material.set_editor_property("translucency_lighting_mode", modes.TLM_SURFACE_PER_PIXEL_LIGHTING)
            if normal := recipe["normal"]:
                material.set_editor_property("tangent_space_normal", False)
                node = custom_node(material, name, normal["code"], normal["inputs"], kinds.CMOT_FLOAT3, layers=custom)
                EDIT.connect_material_property(node, "", unreal.MaterialProperty.MP_NORMAL)
            if any(entry["name"] == "own_light" for entry in more):
                target = unreal.MaterialProperty.MP_EMISSIVE_COLOR
                if not EDIT.connect_material_property(custom, "own_light", target):
                    raise RuntimeError(f"{name}: own_light is not connected")
            # Without a layer that says how it shines, only the colour of the surface, as our renderer has it.
            plain = [(0, "BASE_COLOR")] if recipe["smoke"] else []
            for value, target, given in ((0, "SPECULAR", "shine"), (1, "ROUGHNESS", "dull")):
                if not any(entry["name"] == given for entry in more):
                    plain.append((value, target))
                elif not EDIT.connect_material_property(
                    custom, given, getattr(unreal.MaterialProperty, f"MP_{target}")
                ):
                    raise RuntimeError(f"{name}: {given} is not connected")
            for value, target in plain:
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
