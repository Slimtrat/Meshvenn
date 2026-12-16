"""Render mutually exclusive library presets from actual exported GLBs on the native rig."""

import argparse
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--pack", type=Path, required=True)
p.add_argument("--size", type=int, default=900)
a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
folder = a.pack.resolve()
if not 256 <= a.size <= 1600:
    raise ValueError("Bounded review resolution required")
pack = json.loads((folder / "pack.json").read_bytes())
if pack["pack_id"] != "stytch-patchwork-library-v1" or len(pack["modules"]) != 10:
    raise ValueError("Unexpected style library")
by_id = {m["id"]: m for m in pack["modules"]}
if len(by_id) != 10:
    raise ValueError("Duplicate catalogue identity")
for choice in pack["presets"]:
    ids = choice["module_ids"]
    if len(ids) != len(set(ids)) or not set(ids) <= set(by_id):
        raise ValueError("Unknown/repeated preset identity")
    regions = [by_id[id]["replaces_region"] for id in ids]
    if len(regions) != len(set(regions)):
        raise ValueError("Two replacements cannot occupy one region")
bpy.ops.wm.open_mainfile(filepath=str(folder / "source.blend"), use_scripts=False)
scene = bpy.context.scene
source = bpy.data.objects["MeshvennScan"]
rig = source.find_armature()
for obj in scene.objects:
    if "meshvenn_workshop_module" in obj:
        obj.hide_render = True
models = {}
for definition in pack["modules"]:
    before = set(scene.objects)
    bpy.ops.import_scene.gltf(
        filepath=str(folder / definition["skinned"]["file"]), disable_bone_shape=True
    )
    added = set(scene.objects) - before
    meshes = [o for o in added if o.type == "MESH"]
    if len(meshes) != 1:
        raise ValueError("One exported module mesh required")
    obj = meshes[0]
    matrix = obj.matrix_world.copy()
    obj.parent = None
    obj.matrix_world = matrix
    for modifier in obj.modifiers:
        if modifier.type != "ARMATURE":
            raise ValueError("Unexpected rendered modifier")
        modifier.object = rig
    for extra in added - {obj}:
        bpy.data.objects.remove(extra, do_unlink=True)
    models[obj] = definition
if len([o for o in scene.objects if o.type == "ARMATURE"]) != 1:
    raise ValueError("Duplicate preview skeleton")
for obj in list(scene.objects):
    if obj.type in {"LIGHT", "CAMERA"}:
        bpy.data.objects.remove(obj, do_unlink=True)
world = bpy.data.worlds.new("Patchwork module studio")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (
    0.12,
    0.17,
    0.20,
    1,
)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.4
scene.world = world
camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
scene.collection.objects.link(camera)
scene.camera = camera
camera.data.type = "ORTHO"
camera.data.ortho_scale = 2.65
camera.location = (2.7, -7, 3)
camera.rotation_euler = (
    (Vector((0, 0, 1.03)) - camera.location).to_track_quat("-Z", "Y").to_euler()
)
for name, loc, power, size in (
    ("Key", (-3, -4, 5), 400, 4),
    ("Fill", (4, -1, 3), 220, 3),
    ("Rim", (1, 4, 4), 380, 3),
):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = power
    data.shape = "DISK"
    data.size = size
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = (
        (Vector((0, 0, 1.1)) - obj.location).to_track_quat("-Z", "Y").to_euler()
    )
ground = min((source.matrix_world @ v.co).z for v in source.data.vertices) - 0.008
bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, ground))
floor = bpy.context.object
material = bpy.data.materials.new("Studio ground")
material.diffuse_color = (0.045, 0.065, 0.08, 1)
floor.data.materials.append(material)
scene.render.engine = "CYCLES"
scene.cycles.samples = 32
scene.cycles.use_denoising = True
scene.render.resolution_x = a.size
scene.render.resolution_y = a.size
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = False
scene.view_settings.view_transform = "AgX"
(folder / "previews").mkdir(exist_ok=True)
records = []
for choice in pack["presets"]:
    selected = set(choice["module_ids"])
    replaced = {by_id[id]["replaces_region"] for id in selected}
    if len(replaced) != len(selected):
        raise ValueError("Overlapping preset regions")
    for obj, definition in models.items():
        obj.hide_render = definition["id"] not in selected
    for region, name in pack["target"]["region_nodes"].items():
        bpy.data.objects[name].hide_render = region in replaced
    source.hide_render = True
    visible = {m["id"] for o, m in models.items() if not o.hide_render}
    if visible != selected:
        raise ValueError("Unexpected visible catalogue entries")
    scene.render.filepath = str(folder / "previews" / (choice["id"] + ".png"))
    bpy.ops.render.render(write_still=True)
    records.append(
        dict(
            preset_id=choice["id"],
            module_ids=choice["module_ids"],
            hidden_native_regions=sorted(replaced),
            module_count=len(selected),
            one_replacement_per_region=True,
            actual_exported_glbs=True,
            native_skeletons=1,
        )
    )
(folder / "preset-preview.json").write_text(
    json.dumps(
        dict(
            schema_version=1,
            presets=records,
            scope="Actual exported module GLBs; mutually exclusive region selections; render review only, no artistic/physics/consumer admission",
        ),
        indent=2,
    )
    + "\n",
    encoding="utf-8",
    newline="\n",
)
print(
    "STYLE LIBRARY RENDER PASS: five actual preset renders, never ten modules equipped at once"
)
