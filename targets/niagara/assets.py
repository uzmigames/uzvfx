"""Inside Unreal: textures, meshes and material instances of a recipe, made from the files of a package or read back.

What is read has the shape of the recipe (see plan.py), so that `differences` can compare both.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import unreal
from job import Json

EDIT = unreal.MaterialEditingLibrary
ASSETS = unreal.EditorAssetLibrary
TOOLS = unreal.AssetToolsHelpers.get_asset_tools()
WRAP, CLAMP = unreal.TextureAddress.TA_WRAP, unreal.TextureAddress.TA_CLAMP
COMPRESSIONS = {
    "BC7": unreal.TextureCompressionSettings.TC_BC7,
    "HDR": unreal.TextureCompressionSettings.TC_HDR_COMPRESSED,
}


def load(path: str) -> Any:
    asset = ASSETS.load_asset(path)
    if asset is None:
        raise RuntimeError(f"no such asset: {path}")
    return asset


def save(asset: Any) -> None:
    if not ASSETS.save_loaded_asset(asset, False):
        raise RuntimeError(f"not saved: {asset.get_path_name()}")


def bring(file: Path, folder: str, name: str, beside: tuple[str, ...] = (), **how: Any) -> Any:
    """Imports one file as one asset, and those that have to come with it."""
    task = unreal.AssetImportTask()
    task.set_editor_properties(
        {
            "filename": str(file),
            "destination_path": folder,
            "destination_name": name,
            "automated": True,
            "save": False,
            "async_": False,
            **how,
        }
    )
    TOOLS.import_asset_tasks([task])
    made = [str(path) for path in task.get_editor_property("imported_object_paths")]
    if sorted(made) != sorted(f"{folder}/{one}.{one}" for one in (name, *beside)):
        raise RuntimeError(f"{file.name}: the import gave {made or 'nothing'}")
    return load(f"{folder}/{name}")


def build_texture(folder: str, recipe: Json, files: Path) -> None:
    # The old factory: Interchange asks the settings of the project what a picture is meant to be.
    texture = bring(files / recipe["file"], folder, recipe["name"], factory=unreal.TextureFactory())
    address = WRAP if recipe["tiling"] else CLAMP
    texture.set_editor_properties(
        {
            "srgb": recipe["srgb"],
            "compression_settings": COMPRESSIONS[recipe["compression"]],
            "address_x": address,
            "address_y": address,
            "virtual_texture_streaming": False,
            "lod_group": unreal.TextureGroup.TEXTUREGROUP_EFFECTS,
            "mip_gen_settings": unreal.TextureMipGenSettings.TMGS_SIMPLE_AVERAGE,
        }
    )
    save(texture)


def read_texture(path: str) -> Json:
    texture = load(path)
    names = {setting: name for name, setting in COMPRESSIONS.items()}
    compression = texture.get_editor_property("compression_settings")
    return {
        "name": texture.get_name(),
        "srgb": texture.get_editor_property("srgb"),
        "tiling": [texture.get_editor_property(f"address_{axis}") for axis in "xy"] == [WRAP, WRAP],
        "compression": names.get(compression, str(compression)),
    }


def mesh_pipeline(skeletal: bool) -> Any:
    """One mesh with the nodes of the file applied, as our renderer reads it, and nothing beside it. If it is skeletal,
    it has a single bone."""
    pipeline = unreal.InterchangeGenericAssetsPipeline()
    pipeline.set_editor_properties({"use_source_name_for_asset": False, "scene_name_sub_folder": False})
    pipeline.get_editor_property("common_meshes_properties").set_editor_properties(
        {
            "force_all_mesh_as_type": unreal.InterchangeForceMeshType.IFMT_SKELETAL_MESH
            if skeletal
            else unreal.InterchangeForceMeshType.IFMT_STATIC_MESH,
            "bake_meshes": True,
            "recompute_normals": False,
            "use_full_precision_u_vs": True,
        }
    )
    pipeline.get_editor_property("mesh_pipeline").set_editor_properties(
        {
            "combine_static_meshes_behavior": unreal.InterchangeCombineStaticMeshesBehavior.ALL,
            "collision": False,
            "build_nanite": False,
            "create_physics_asset": False,
            "generate_lightmap_u_vs": False,
        }
    )
    pipeline.get_editor_property("animation_pipeline").set_editor_property("import_animations", False)
    materials = pipeline.get_editor_property("material_pipeline")
    materials.set_editor_property("import_materials", False)
    materials.get_editor_property("texture_pipeline").set_editor_property("import_textures", False)
    return pipeline


def build_mesh(folder: str, recipe: Json, files: Path) -> None:
    pipeline = mesh_pipeline("skeletal" in recipe)
    pipeline.set_editor_property("asset_name", recipe["name"])
    stack = unreal.InterchangePipelineStackOverride()
    stack.add_pipeline(pipeline)
    bones = (f"{recipe['name']}_Skeleton",) if "skeletal" in recipe else ()
    mesh = bring(files / recipe["file"], folder, recipe["name"], bones, options=stack)
    for name in bones:
        save(load(f"{folder}/{name}"))
        # Particles are born on its skin. No script can ask for an even spread there; a game ticks it in the mesh.
        unreal.SkeletalMeshEditorSubsystem.set_allow_cpu_access(mesh, True)
    if "sampled" in recipe:
        # Particles are born on it: evenly over its surface, also where the CPU does it.
        mesh.set_editor_properties({"allow_cpu_access": True, "support_uniformly_distributed_sampling": True})
    save(mesh)


def read_mesh(path: str) -> Json:
    mesh = load(path)
    if isinstance(mesh, unreal.SkeletalMesh):
        bounds = mesh.get_bounds()
        low, high = bounds.origin - bounds.box_extent, bounds.origin + bounds.box_extent
        return {
            "name": mesh.get_name(),
            "materials": len(mesh.get_editor_property("materials")),
            "min": [low.x, low.y, low.z],
            "max": [high.x, high.y, high.z],
        }
    box = mesh.get_bounding_box()
    return {
        "name": mesh.get_name(),
        "materials": len(mesh.get_editor_property("static_materials")),
        "triangles": mesh.get_num_triangles(0),
        "min": [box.min.x, box.min.y, box.min.z],
        "max": [box.max.x, box.max.y, box.max.z],
    }


def build_instance(folder: str, recipe: Json) -> None:
    factory = unreal.MaterialInstanceConstantFactoryNew()
    instance = TOOLS.create_asset(recipe["name"], folder, unreal.MaterialInstanceConstant, factory)
    EDIT.set_material_instance_parent(instance, load(recipe["master"]))
    for name, numbers in recipe["vectors"].items():
        EDIT.set_material_instance_vector_parameter_value(instance, name, unreal.LinearColor(*numbers))
    for name, number in recipe.get("scalars", {}).items():
        EDIT.set_material_instance_scalar_parameter_value(instance, name, number)
    for name, texture in recipe["textures"].items():
        EDIT.set_material_instance_texture_parameter_value(instance, name, load(texture))
    save(instance)


def read_instance(path: str) -> Json:
    instance = load(path)

    def numbers(name: str) -> list[float]:
        color = EDIT.get_material_instance_vector_parameter_value(instance, name)
        return [color.r, color.g, color.b, color.a]

    def texture(name: str) -> str:
        found = EDIT.get_material_instance_texture_parameter_value(instance, name)
        return str(found.get_path_name()) if found else "nothing"

    return {
        "name": instance.get_name(),
        "master": instance.get_editor_property("parent").get_path_name(),
        "vectors": {str(name): numbers(name) for name in EDIT.get_vector_parameter_names(instance)},
        "scalars": {
            str(name): EDIT.get_material_instance_scalar_parameter_value(instance, name)
            for name in EDIT.get_scalar_parameter_names(instance)
        },
        "textures": {str(name): texture(name) for name in EDIT.get_texture_parameter_names(instance)},
    }


def build(folder: str, job: Json) -> None:
    files = Path(job["files"])
    for recipe in job["textures"]:
        build_texture(folder, recipe, files)
    for recipe in job["meshes"]:
        build_mesh(folder, recipe, files)
    for recipe in job["materials"]:
        build_instance(folder, recipe)


def read(folder: str, job: Json) -> Json:
    readers = {"textures": read_texture, "meshes": read_mesh, "materials": read_instance}
    return {kind: [reader(f"{folder}/{recipe['name']}") for recipe in job[kind]] for kind, reader in readers.items()}
