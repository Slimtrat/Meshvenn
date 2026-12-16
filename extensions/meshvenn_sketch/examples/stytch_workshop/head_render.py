"""Render the actual image-derived head GLB after reimport."""

import argparse
import json
from pathlib import Path
import sys
import bpy
from mathutils import Vector

p = argparse.ArgumentParser()
p.add_argument("--pack", type=Path, required=True)
p.add_argument("--size", type=int, default=900)
a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
folder = a.pack.resolve()
pack = json.loads((folder / "pack.json").read_bytes())
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(
    filepath=str(folder / pack["modules"][0]["skinned"]["file"]),
    disable_bone_shape=True,
)
scene = bpy.context.scene
world = bpy.data.worlds.new("Artisan studio")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (
    0.13,
    0.18,
    0.22,
    1,
)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.4
scene.world = world
camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
scene.collection.objects.link(camera)
scene.camera = camera
camera.data.type = "ORTHO"
camera.data.ortho_scale = 0.68
center = Vector((0.00594, 0.003, 1.695))
for name, loc, power, size in (
    ("Key", (-2, -3, 4), 240, 3),
    ("Fill", (3, -1, 2), 150, 3),
    ("Rim", (1, 3, 3), 260, 3),
):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = power
    data.size = size
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = (center - obj.location).to_track_quat("-Z", "Y").to_euler()
scene.render.engine = "CYCLES"
scene.cycles.samples = 24
scene.cycles.use_denoising = True
scene.render.resolution_x = scene.render.resolution_y = a.size
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "AgX"
(folder / "previews").mkdir(exist_ok=True)
for name, offset in (
    ("front", (0, -3, 0.08)),
    ("detail", (1.35, -3, 0.25)),
    ("side", (3, 0, 0.08)),
    ("back", (0, 3, 0.08)),
):
    camera.location = center + Vector(offset)
    camera.rotation_euler = (
        (center - camera.location).to_track_quat("-Z", "Y").to_euler()
    )
    scene.render.filepath = str(folder / "previews" / (name + ".png"))
    bpy.ops.render.render(write_still=True)
print("HEAD RENDER PASS: actual reimported GLB")
