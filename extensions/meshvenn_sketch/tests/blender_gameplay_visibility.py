"""Reject equipment hidden inside its actual reference body in all six views."""

import argparse
import json
import math
from pathlib import Path
import sys
import bpy
from mathutils import Vector

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--pack", type=Path, required=True)
p.add_argument("--output", type=Path, required=True)
p.add_argument("--negative-control", action="store_true")
a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
a.pack=a.pack.resolve();a.output=a.output.resolve()
a.output.mkdir(parents=True, exist_ok=False)
HERE = Path(__file__).resolve().parents[1] / "examples/stytch_workshop"
sys.path.insert(0, str(HERE))
import glb

pack = json.loads((a.pack / "pack.json").read_text("utf-8"))
source_sha = glb.digest(a.pack / "source.blend")
bpy.ops.wm.open_mainfile(filepath=str(a.pack / "source.blend"), use_scripts=False)
scene = bpy.context.scene
for obj in scene.objects:
    obj.hide_render = True
source = bpy.data.objects["MeshvennScan"]
body_replacements = pack["pack_id"] in ("stytch-body-v1", "stytch-imagegen-harvest-v1")
regions = {
    region: bpy.data.objects[pack["target"].get("region_nodes",{}).get(region,"Doll_" + region.replace("-", "_"))]
    for region in ("body-core", "left-arm", "right-arm", "left-leg", "right-leg")
}
occluders = list(regions.values()) if body_replacements else [source]
models = {
    json.loads(o["meshvenn_workshop_module"])["id"]: o
    for o in scene.objects
    if "meshvenn_workshop_module" in o
}
if a.negative_control:
    hidden = models[pack["modules"][0]["id"]]
    center = Vector((0, 0, 1.1)) if pack["pack_id"]=="stytch-imagegen-harvest-v1" else Vector((0, -2, 40))
    old_center = sum((v.co for v in hidden.data.vertices), Vector()) / len(
        hidden.data.vertices
    )
    for vertex in hidden.data.vertices:
        vertex.co = center + (vertex.co - old_center) * 0.01
    hidden.data.update()
    bpy.context.view_layer.update()


def flat(name, color):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    emission = m.node_tree.nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (*color, 1)
    output = m.node_tree.nodes.new("ShaderNodeOutputMaterial")
    m.node_tree.links.new(emission.outputs[0], output.inputs["Surface"])
    return m


white, black = flat("Diagnostic module", (1, 1, 1)), flat(
    "Diagnostic occluder", (0, 0, 0)
)
for obj in [*occluders, *models.values()]:
    obj.data.materials.clear()
    obj.data.materials.append(black if obj in occluders else white)
    for face in obj.data.polygons:
        face.material_index = 0
world = bpy.data.worlds.new("Diagnostic black")
world.color = (0, 0, 0)
scene.world = world
scene.render.engine = "CYCLES"
scene.cycles.samples = 1
scene.cycles.use_denoising = False
scene.render.resolution_x = scene.render.resolution_y = 128
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = False
scene.view_settings.view_transform = "Standard"
data = bpy.data.cameras.new("Diagnostic camera")
camera = bpy.data.objects.new("Diagnostic camera", data)
scene.collection.objects.link(camera)
scene.camera = camera
data.type = "ORTHO"
directions = [
    (0, -1, 0.1),
    (0, 1, 0.1),
    (1, -1, 0.3),
    (-1, -1, 0.3),
    (1, 1, 0.3),
    (-1, 1, 0.3),
]
results = []
for definition in pack["modules"]:
    obj = models[definition["id"]]
    obj.hide_render = False
    points = [obj.matrix_world @ Vector(v) for v in obj.bound_box]
    low = Vector([min(p[i] for p in points) for i in range(3)])
    high = Vector([max(p[i] for p in points) for i in range(3)])
    center = (low + high) * 0.5
    data.ortho_scale = max(high - low) * 1.6
    observed = []
    for index, direction in enumerate(directions):
        camera.location = center + Vector(direction).normalized() * 3
        camera.rotation_euler = (
            (center - camera.location).to_track_quat("-Z", "Y").to_euler()
        )
        counts = []
        for body_visible in (False, True):
            if body_replacements:
                for region, mesh in regions.items():
                    mesh.hide_render = (
                        not body_visible or region == definition["replaces_region"]
                    )
            else:
                source.hide_render = not body_visible
            image_path = (
                a.output
                / f"{definition['id']}-{index}-{'worn' if body_visible else 'alone'}.png"
            )
            scene.render.filepath = str(image_path)
            bpy.ops.render.render(write_still=True)
            image = bpy.data.images.load(str(image_path), check_existing=False)
            pixels = list(image.pixels)
            bpy.data.images.remove(image)
            counts.append(sum(pixels[i] > 0.5 for i in range(0, len(pixels), 4)))
        if counts[0] < 16:
            raise ValueError("Insufficient projected module support")
        observed.append(
            dict(
                view=index,
                alone_pixels=counts[0],
                visible_pixels=counts[1],
                fraction=counts[1] / counts[0],
            )
        )
    best = max(v["fraction"] for v in observed)
    results.append(
        dict(
            id=definition["id"],
            sha256=definition["skinned"]["sha256"],
            best_visible_fraction=best,
            views=observed,
            passed=best >= 0.60,
        )
    )
    obj.hide_render = True
report = dict(
    schema_version=1,
    min_best_visible_fraction=0.60,
    source_sha256=source_sha,
    modules=results,
    passed=all(r["passed"] for r in results),
    synthetic_hidden_control=a.negative_control,
    replaced_regions_hidden=body_replacements,
    scope="Six matched source/occluder masks; a visibility guard, not a beauty, clearance or all-pose penetration certificate",
)
((a.output if a.negative_control else a.pack) / "visibility.json").write_text(
    json.dumps(report, indent=2) + "\n", encoding="utf-8"
)
assert glb.digest(a.pack / "source.blend") == source_sha
print(
    "VISIBILITY",
    [(r["id"], round(r["best_visible_fraction"], 3)) for r in results],
    flush=True,
)
if not report["passed"]:
    raise ValueError("Some equipment is insufficiently visible on its reference")
