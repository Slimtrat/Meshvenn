"""Fit and export the image-derived head on the immutable native 47BC skin."""

import argparse
import json
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
ROOT = next(
    (
        p
        for p in HERE.parents
        if (p / "extensions/meshvenn_sketch").is_dir() and (p / "example/v2").is_dir()
    ),
    None,
)
sys.path.insert(0, str(HERE))
import author
import glb

PACK_ID = "stytch-imagegen-head-v1"
TARGET_SHA = "47bcd4a8d9965584d8fca38399a2e680b6277522061c5dce7f11743b991757f0"


def save(path, value):
    path.write_text(
        json.dumps(value, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def run(reconstruction, output):
    if output.exists():
        raise FileExistsError("Choose a fresh head pack output")
    target_folder = ROOT / "example/v2/modular/StytchDummyClothJoints"
    if glb.digest(target_folder / "character.glb") != TARGET_SHA:
        raise ValueError("Foreign character source")
    mesh = json.loads((reconstruction / "mesh.json").read_bytes())
    generation = json.loads((reconstruction / "generation.json").read_bytes())
    if generation["verification_status"] != "unknown" or any(
        v["camera_verified"] for v in generation["views"]
    ):
        raise ValueError("Generated cameras cannot be certified")
    bpy.ops.wm.open_mainfile(
        filepath=str(target_folder / "source.blend"), use_scripts=False
    )
    source = bpy.data.objects["MeshvennScan"]
    rig = source.find_armature()
    snapshot = author.source_snapshot(source, rig)
    joint = (
        source.matrix_world.inverted()
        @ rig.matrix_world
        @ rig.data.bones["head"].head_local
    )
    z_min = min(p[2] for p in mesh["vertices"])
    z_max = max(p[2] for p in mesh["vertices"])
    spec = json.loads((target_folder / "authoring.json").read_bytes())
    owners = spec["ownership"][source.name]
    low = set()
    high = set()
    for face, owner in zip(source.data.polygons, owners):
        if owner != "body-core":
            continue
        center = sum(
            (source.matrix_world @ source.data.vertices[v].co).z for v in face.vertices
        ) / len(face.vertices)
        if 1.45 <= center < 1.53:
            low.update(face.vertices)
        elif center >= 1.53:
            high.update(face.vertices)
    seam = [
        source.matrix_world @ source.data.vertices[v].co for v in sorted(low & high)
    ]
    if len(seam) != 27:
        raise ValueError("Immutable native collar seam changed")
    # Fit the image-derived volume around the exact native collar boundary.
    # No primitives are substituted: only global vertical/transverse scaling.
    selected = None
    for bottom in (1.43, 1.42, 1.41, 1.40, 1.39):
        scale = (1.94 - bottom) / (z_max - z_min)
        for transverse in (1.0, 1.05, 1.10, 1.15, 1.20, 1.25, 1.30):
            points = [
                (
                    joint.x + (x - 0.5) * scale * transverse,
                    joint.y + (y - 0.5) * scale * transverse,
                    bottom + (z - z_min) * scale,
                )
                for x, y, z in mesh["vertices"]
            ]
            volume = (
                sum(
                    Vector(points[f[0]]).dot(
                        Vector(points[f[i]]).cross(Vector(points[f[i + 1]]))
                    )
                    for f in mesh["faces"]
                    for i in range(1, len(f) - 1)
                )
                / 6
            )
            faces = (
                mesh["faces"]
                if volume > 0
                else [tuple(reversed(f)) for f in mesh["faces"]]
            )
            tree = BVHTree.FromPolygons(points, faces)
            distances = []
            for point in seam:
                q, n, _, distance = tree.find_nearest(point)
                distances.append(
                    distance if q is not None and (point - q).dot(n) < 0 else -distance
                )
            if min(distances) >= 0.001:
                selected = (points, bottom, scale, transverse, distances)
                break
        if selected:
            break
    if not selected:
        raise ValueError(
            "Image-derived head cannot contain the native collar seam within bounded fit choices"
        )
    vertices, bottom, scale, transverse, seam_distances = selected
    model = SimpleNamespace(
        vertices=vertices,
        faces=mesh["faces"],
        bones=["head"] * len(vertices),
        materials=[0] * len(mesh["faces"]),
        uvs=mesh["uvs"],
    )
    module = dict(
        id="artisan-head-imagegen-v1",
        label="Tete Bouton sylvestre",
        category="replacement",
        family="body",
        parent_joint="head",
        owner_region="head",
        replaces_region="head",
        socket_id=None,
        consumer_mount=None,
        native_chain=["head"],
        compatibility=dict(
            exclusive_region="head",
            normalization="inherit-once",
            physical_contact_qualified=False,
        ),
        design_intent=dict(implemented_gameplay=False),
        model=model,
    )
    material = bpy.data.materials.new("ImageGen head projection color")
    material.use_nodes = True
    principled = material.node_tree.nodes.get("Principled BSDF")
    principled.inputs["Roughness"].default_value = 0.73
    principled.inputs["Metallic"].default_value = 0.0
    tex = material.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(
        str(reconstruction / "projection-atlas.png"), check_existing=False
    )
    tex.image.pack()
    material.node_tree.links.new(tex.outputs["Color"], principled.inputs["Base Color"])
    collection = bpy.data.collections.new("ImageGen MeshVenn Head")
    bpy.context.scene.collection.children.link(collection)
    obj = author.create(module, source, rig, [material], collection)
    doc, binary = glb.read(target_folder / "character.glb")
    profile = glb.joint_profile(doc, binary)
    spec = json.loads((target_folder / "authoring.json").read_bytes())
    target = dict(
        character_sha256=TARGET_SHA,
        source_sha256=glb.digest(target_folder / "source.blend"),
        coordinates=spec["coordinates"],
        sockets=spec["sockets"],
        joint_profile=profile,
        source_snapshot_sha256=snapshot,
    )
    output.mkdir(parents=True)
    (output / "skinned").mkdir()
    (output / "attachments").mkdir()
    path = output / "skinned" / (module["id"] + ".glb")
    author.export_module(obj, rig, path)
    doc, binary = glb.read(path)
    glb.check_rig(doc, binary, profile)
    if len(doc["meshes"]) != 1 or len(doc["skins"]) != 1 or doc.get("animations"):
        raise ValueError("Invalid head export")
    glb.module_metadata(
        path,
        {
            **module,
            "contract": "meshvenn.sketch.module-asset",
            "version": 1,
            "target_character_sha256": TARGET_SHA,
        },
    )
    world = [(p[0], p[2], -p[1]) for p in vertices]
    minimum = [min(p[i] for p in world) for i in range(3)]
    maximum = [max(p[i] for p in world) for i in range(3)]
    record = {
        **module,
        "appearance": {"albedo": generation["atlas"]},
        "skinned": dict(
            file=path.relative_to(output).as_posix(),
            sha256=glb.digest(path),
            binding="reuse-native-skin-by-name",
            deform_bones=["head"],
        ),
        "geometry": dict(
            frame="normalized-gltf-world-rest",
            bounds_min_m=minimum,
            bounds_max_m=maximum,
            dimensions_m=[b - a for a, b in zip(minimum, maximum)],
            triangles=sum(len(f) - 2 for f in model.faces),
            primitives=1,
            mass_kg=None,
            collision_shape=None,
        ),
    }
    if author.source_snapshot(source, rig) != snapshot:
        raise ValueError("Original rig/body/weights changed")
    source.hide_render = True
    source.hide_set(True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output / "source.blend"))
    manifest = dict(
        contract="meshvenn.sketch.module-pack",
        version=1,
        pack_id=PACK_ID,
        target=target,
        modules=[record],
        authoring_mode="imagegen-alpha-native-visual-hull",
        verification_status="unknown",
        fit=dict(
            uniform_scale=scale,
            source_z_interval=[z_min, z_max],
            target_blender_z_interval_m=[bottom, 1.94],
            transverse_scale_factor=transverse,
            collar_seam_points=len(seam),
            collar_seam_min_inside_margin_m=min(seam_distances),
            collar_seam_signed_margins_m=seam_distances,
            bone="head",
            normalization="inherit-once",
            neck_connector="Generated connector excluded in source-image masks; exact native collar integration separate",
        ),
        editable_source=dict(
            file="source.blend", sha256=glb.digest(output / "source.blend")
        ),
    )
    save(output / "pack.json", manifest)
    shutil.copyfile(
        reconstruction / "projection-atlas.png", output / "projection-atlas.png"
    )
    shutil.copyfile(reconstruction / "generation.json", output / "generation.json")
    shutil.copytree(reconstruction / "masks", output / "reconstruction-masks")
    print(
        "HEAD AUTHOR PASS",
        record["geometry"]["triangles"],
        "triangles",
        json.dumps(record["geometry"]),
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reconstruction", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    run(a.reconstruction.resolve(), a.output.resolve())
