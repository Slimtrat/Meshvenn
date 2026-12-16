"""Studio review of the actual exported image-derived character modules."""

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
    raise ValueError("Bounded image size required")
pack = json.loads((folder / "pack.json").read_bytes())
bpy.ops.wm.open_mainfile(filepath=str(folder / "source.blend"), use_scripts=False)
scene = bpy.context.scene
source = bpy.data.objects["MeshvennScan"]
rig = source.find_armature()
for obj in scene.objects:
    if "meshvenn_workshop_module" in obj:
        obj.hide_render = True
models = {}
rigs = [rig]
for module in pack["modules"]:
    before = set(scene.objects)
    bpy.ops.import_scene.gltf(
        filepath=str(folder / module["skinned"]["file"]), disable_bone_shape=True
    )
    mesh = next(o for o in set(scene.objects) - before if o.type == "MESH")
    models[mesh] = module
    rigs.append(mesh.find_armature())
for obj in list(scene.objects):
    if obj.type in {"LIGHT", "CAMERA"}:
        bpy.data.objects.remove(obj, do_unlink=True)
world = bpy.data.worlds.new("Handmade workshop studio")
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
mat = bpy.data.materials.new("Studio ground")
mat.diffuse_color = (0.045, 0.065, 0.08, 1)
floor.data.materials.append(mat)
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
regions = pack["target"]["region_nodes"]


def render(
    name,
    selection="all",
    location=(2.7, -7, 3),
    at=(0, 0, 1.03),
    scale=2.65,
    detail=False,
):
    chosen = []
    for obj, module in models.items():
        show = selection == "all" or module["id"] == selection
        obj.hide_render = not show
        if show:
            chosen.append(module)
    replaced = {m["replaces_region"] for m in chosen}
    for region, node in regions.items():
        bpy.data.objects[node].hide_render = detail or region in replaced
    source.hide_render = True
    camera.location = location
    camera.data.ortho_scale = scale
    camera.rotation_euler = (
        (Vector(at) - camera.location).to_track_quat("-Z", "Y").to_euler()
    )
    scene.render.filepath = str(folder / "previews" / (name + ".png"))
    bpy.ops.render.render(write_still=True)


render("native", selection="native")
render("complete")
render("front", location=(0, -7, 1.03))
render("back", location=(0, 7, 1.03))
for obj, module in models.items():
    points = [obj.matrix_world @ Vector(v) for v in obj.bound_box]
    low = Vector([min(p[k] for p in points) for k in range(3)])
    high = Vector([max(p[k] for p in points) for k in range(3)])
    center = (low + high) * 0.5
    render(
        module["id"] + "-detail",
        selection=module["id"],
        location=center + Vector((0.45, -2, 0.55)),
        at=center,
        scale=max(high - low) * 1.5,
        detail=True,
    )
for current in rigs:
    for name, value in (
        ("head", (0.0, 0.45, 0)),
        ("forearm.L", (0.95, 0, 0)),
        ("thigh.R", (-0.3, 0, 0)),
        ("shin.R", (0.65, 0, 0)),
    ):
        bone = current.pose.bones[name]
        bone.rotation_mode = "XYZ"
        bone.rotation_euler = value
bpy.context.view_layer.update()
render("articulated")
print(
    "CHARACTER SET RENDER PASS: actual GLBs, native comparison, four details, articulation"
)
