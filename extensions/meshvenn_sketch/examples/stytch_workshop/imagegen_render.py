"""Preview the actual exported image-derived arm on the latest dummy."""

import argparse
import json
import math
from pathlib import Path
import sys
import bpy
from mathutils import Vector

parser = argparse.ArgumentParser()
parser.add_argument("--pack", type=Path, required=True)
parser.add_argument("--size", type=int, default=900)
args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
folder = args.pack.resolve()
pack = json.loads((folder / "pack.json").read_bytes())
bpy.ops.wm.open_mainfile(filepath=str(folder / "source.blend"), use_scripts=False)
scene = bpy.context.scene
source = bpy.data.objects["MeshvennScan"]
rig = source.find_armature()
for obj in scene.objects:
    if "meshvenn_workshop_module" in obj:
        obj.hide_render = True
before = set(scene.objects)
bpy.ops.import_scene.gltf(
    filepath=str(folder / pack["modules"][0]["skinned"]["file"]),
    disable_bone_shape=True,
)
added = set(scene.objects) - before
module = next(o for o in added if o.type == "MESH")
module_rig = module.find_armature()
for obj in list(scene.objects):
    if obj.type in {"LIGHT", "CAMERA"}:
        bpy.data.objects.remove(obj, do_unlink=True)
world = bpy.data.worlds.new("Arm studio")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (
    0.13,
    0.18,
    0.22,
    1,
)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.35
scene.world = world
camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
scene.collection.objects.link(camera)
scene.camera = camera
camera.data.type = "ORTHO"
camera.data.ortho_scale = 2.55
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
mat = bpy.data.materials.new("Ground")
mat.diffuse_color = (0.045, 0.065, 0.08, 1)
floor.data.materials.append(mat)
scene.render.engine = "CYCLES"
scene.cycles.samples = 32
scene.cycles.use_denoising = True
scene.render.resolution_x = args.size
scene.render.resolution_y = args.size
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = False
scene.view_settings.view_transform = "AgX"
(folder / "previews").mkdir(exist_ok=True)
regions = pack["target"]["region_nodes"]


def render(name, loc, at=(0, 0, 1.05), scale=2.55, native=False, detail=False):
    module.hide_render = native
    for region, node in regions.items():
        bpy.data.objects[node].hide_render = detail or (
            region == "left-arm" and not native
        )
    camera.data.ortho_scale = scale
    camera.location = loc
    camera.rotation_euler = (
        (Vector(at) - camera.location).to_track_quat("-Z", "Y").to_euler()
    )
    scene.render.filepath = str(folder / "previews" / (name + ".png"))
    bpy.ops.render.render(write_still=True)


render("native", (1.7, -6, 2.4), native=True)
render("mounted", (1.7, -6, 2.4))
render("front", (0, -6, 1.05))
render("back", (0, 6, 1.05))
center = module.matrix_world @ sum((Vector(p) for p in module.bound_box), Vector()) / 8
render("detail", center + Vector((0.35, -1.7, 0.65)), center, 1.05, detail=True)
render("detail-top", center + Vector((0, -0.8, 1.7)), center, 1.05, detail=True)
for current in (rig, module_rig):
    current.pose.bones["forearm.L"].rotation_mode = "XYZ"
    current.pose.bones["forearm.L"].rotation_euler.x = math.pi / 2
bpy.context.view_layer.update()
render("elbow-90", (1.7, -6, 2.4))
print("IMAGE MODULE RENDER PASS: reimported GLB, seven views")
