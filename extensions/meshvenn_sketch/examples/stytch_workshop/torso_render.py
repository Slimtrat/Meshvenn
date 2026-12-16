"""Render actual exported derived dummy GLBs, including a legible frontal torso serial."""

import argparse
import json
from pathlib import Path
import sys
import bpy
from mathutils import Vector

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--variant", type=Path, required=True)
p.add_argument("--size", type=int, default=800)
p.add_argument("--samples", type=int, default=24)
a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
folder = a.variant.resolve()
report = json.loads((folder / "generation.json").read_bytes())
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(
    filepath=str(folder / "character.glb"), disable_bone_shape=True
)
scene = bpy.context.scene
world = bpy.data.worlds.new("Torso generation studio")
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
for name, loc, power, size in (
    ("Key", (-3, -4, 5), 320, 4),
    ("Fill", (4, -1, 3), 160, 3),
    ("Rim", (1, 4, 4), 380, 3),
):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = power
    data.size = size
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = (
        (Vector((0, 0, 1.1)) - obj.location).to_track_quat("-Z", "Y").to_euler()
    )
meshes = [o for o in scene.objects if o.type == "MESH"]
minimum = min((o.matrix_world @ v.co).z for o in meshes for v in o.data.vertices)
bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, minimum - 0.008))
floor = bpy.context.object
material = bpy.data.materials.new("Studio floor")
material.diffuse_color = (0.045, 0.065, 0.08, 1)
floor.data.materials.append(material)
scene.render.engine = "CYCLES"
scene.cycles.samples = a.samples
scene.cycles.use_denoising = True
scene.render.resolution_x = scene.render.resolution_y = a.size
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "AgX"
(folder / "previews").mkdir(exist_ok=True)
center = report["serial_zone"]["center_x_m"]
height = report["serial_zone"]["center_z_m"]
for name, location, target, scale in (
    ("character", (1.7, -6, 2.4), (0, 0, 1.05), 2.55),
    ("front", (0, -6, 1.05), (0, 0, 1.05), 2.55),
    ("torso-close", (center, -4, height), (center, 0, height), 0.52),
):
    camera.data.ortho_scale = scale
    camera.location = location
    camera.rotation_euler = (
        (Vector(target) - camera.location).to_track_quat("-Z", "Y").to_euler()
    )
    scene.render.filepath = str(folder / "previews" / (name + ".png"))
    bpy.ops.render.render(write_still=True)
print(
    "TORSO GLB RENDER PASS",
    report["appearance"]["serial_text"],
    report["appearance"]["record_id"],
    flush=True,
)
