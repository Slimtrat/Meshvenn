"""Fit an image-derived complete arm to the immutable 47BC reference, never to gameplay."""

import argparse
import json
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace

import bpy
from mathutils import Vector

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
from reference_regions import prepare

PACK_ID = "stytch-crystal-arm-v1"
TARGET_SHA = "47bcd4a8d9965584d8fca38399a2e680b6277522061c5dce7f11743b991757f0"


def save(path, value):
    path.write_text(
        json.dumps(value, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def run(reconstruction, output):
    if output.exists():
        raise FileExistsError("Choose a fresh authored pack output")
    if ROOT is None:
        raise ValueError(
            "Fresh image reconstruction needs the source checkout; saved-mesh reexport does not"
        )
    target_folder = ROOT / "example/v2/modular/StytchDummyClothJoints"
    if glb.digest(target_folder / "character.glb") != TARGET_SHA:
        raise ValueError("Foreign dummy source")
    data = json.loads((reconstruction / "mesh.json").read_bytes())
    generation = json.loads((reconstruction / "generation.json").read_bytes())
    if generation["verification_status"] != "unknown" or any(
        v["camera_verified"] for v in generation["views"]
    ):
        raise ValueError("Generated view cameras must stay explicitly unverified")
    bpy.ops.wm.open_mainfile(
        filepath=str(target_folder / "source.blend"), use_scripts=False
    )
    source = bpy.data.objects["MeshvennScan"]
    rig = source.find_armature()
    snapshot = author.source_snapshot(source, rig)
    spec = json.loads((target_folder / "authoring.json").read_bytes())
    regions = prepare(source, rig, spec)
    joints = {
        b.name: source.matrix_world.inverted() @ rig.matrix_world @ b.head_local
        for b in rig.data.bones
    }
    anchors = data["source_anchors"]
    a, b, c = (joints[n] for n in ("upper_arm.L", "forearm.L", "hand.L"))
    d = c + (c - b).normalized() * 0.22
    native = (a, b, c, d)
    axis = (c - a).normalized()
    y_axis = (Vector((0, 1, 0)) - axis * axis.dot(Vector((0, 1, 0)))).normalized()
    z_axis = axis.cross(y_axis).normalized()
    scales = [
        (native[i + 1] - native[i]).length / (anchors[i + 1] - anchors[i])
        for i in range(3)
    ]

    def fit(point):
        x, y, z = point
        i = 0 if x < anchors[1] else 1 if x < anchors[2] else 2
        t = (x - anchors[i]) / (anchors[i + 1] - anchors[i])
        # Shared transverse scale keeps the three image-derived joint cuts aligned.
        # Fit the shoulder cuff to the actual cloth sleeve. This declared
        # transverse fitting is distinct from image reconstruction.
        shoulder_scale = scales[0] * 1.45
        forearm_scale = scales[1] * 1.15
        blend = max(0.0, min(1.0, (x - anchors[0]) / (anchors[1] - anchors[0])))
        cross_scale = shoulder_scale * (1 - blend) + forearm_scale * blend
        return (
            native[i].lerp(native[i + 1], t)
            + y_axis * y * cross_scale
            + z_axis * z * cross_scale
        )

    model = SimpleNamespace(vertices=[], faces=[], bones=[], materials=[], uvs=[])
    for part in data["parts"]:
        offset = len(model.vertices)
        model.vertices.extend(tuple(fit(p)) for p in part["vertices"])
        model.bones.extend([part["bone"]] * len(part["vertices"]))
        model.faces.extend(tuple(offset + j for j in face) for face in part["faces"])
        model.materials.extend([0] * len(part["faces"]))
        model.uvs.extend(part["uvs"])
    module = dict(
        id="amethyst-arm-l-v1",
        label="Bras Amethyste",
        category="replacement",
        family="body",
        parent_joint="upper_arm.L",
        owner_region="left-arm",
        replaces_region="left-arm",
        socket_id=None,
        consumer_mount=None,
        native_chain=["upper_arm.L", "forearm.L", "hand.L"],
        set_id="amethyst-v1",
        set_role="left-arm",
        gameplay_stats=None,
        compatibility=dict(
            exclusive_region="left-arm",
            normalization="inherit-once",
            physical_contact_qualified=False,
        ),
        design_intent=dict(implemented_gameplay=False),
        model=model,
    )
    material = bpy.data.materials.new("ImageGen four-view projection color")
    material.use_nodes = True
    principled = material.node_tree.nodes.get("Principled BSDF")
    principled.inputs["Roughness"].default_value = 0.25
    principled.inputs["Metallic"].default_value = 0.18
    tex = material.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(
        str(reconstruction / "projection-atlas.png"), check_existing=False
    )
    tex.image.pack()
    material.node_tree.links.new(tex.outputs["Color"], principled.inputs["Base Color"])
    material.node_tree.links.new(
        tex.outputs["Color"], principled.inputs["Emission Color"]
    )
    principled.inputs["Emission Strength"].default_value = 0.08
    collection = bpy.data.collections.new("ImageGen to MeshVenn arm")
    bpy.context.scene.collection.children.link(collection)
    obj = author.create(module, source, rig, [material], collection)
    reference, binary = glb.read(target_folder / "character.glb")
    profile = glb.joint_profile(reference, binary)
    target = dict(
        character_sha256=TARGET_SHA,
        source_sha256=glb.digest(target_folder / "source.blend"),
        coordinates=spec["coordinates"],
        sockets=spec["sockets"],
        joint_profile=profile,
        source_snapshot_sha256=snapshot,
        region_nodes=regions,
    )
    output.mkdir(parents=True)
    (output / "skinned").mkdir()
    (output / "attachments").mkdir()
    path = output / "skinned" / (module["id"] + ".glb")
    author.export_module(obj, rig, path)
    doc, binary = glb.read(path)
    glb.check_rig(doc, binary, profile)
    if len(doc["meshes"]) != 1 or len(doc["skins"]) != 1 or doc.get("animations"):
        raise ValueError("Invalid module export")
    glb.module_metadata(
        path,
        {
            **module,
            "contract": "meshvenn.sketch.module-asset",
            "version": 1,
            "target_character_sha256": TARGET_SHA,
        },
    )
    # Geometry dimensions are measured in glTF world rest, without gameplay mass/contact claims.
    points = [source.matrix_world @ Vector(p) for p in model.vertices]
    world = [(p.x, p.z, -p.y) for p in points]
    minimum = [min(p[i] for p in world) for i in range(3)]
    maximum = [max(p[i] for p in world) for i in range(3)]
    record = {
        **module,
        "appearance": {"albedo": generation["atlas"]},
        "skinned": dict(
            file=path.relative_to(output).as_posix(),
            sha256=glb.digest(path),
            binding="reuse-native-skin-by-name",
            deform_bones=module["native_chain"],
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
    for region, name in regions.items():
        bpy.data.objects[name].hide_render = region == "left-arm"
        bpy.data.objects[name].hide_set(region == "left-arm")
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
            source_anchors_px=anchors,
            native_anchors_m=[list(v) for v in native],
            transverse_shoulder_factor=1.45,
            transverse_forearm_factor=1.15,
            hand_reach_m=0.22,
        ),
        editable_source=dict(
            file="source.blend", sha256=glb.digest(output / "source.blend")
        ),
    )
    save(output / "pack.json", manifest)
    shutil.copyfile(reconstruction / "generation.json", output / "generation.json")
    shutil.copyfile(
        reconstruction / "projection-atlas.png", output / "projection-atlas.png"
    )
    print(
        "IMAGE MODULE AUTHOR PASS",
        record["geometry"]["triangles"],
        "triangles; immutable 47BC rig",
    )


def reexport(from_blend, output):
    """Export saved authored meshes without invoking reconstruction or original inputs."""
    if output.exists():
        raise FileExistsError("Choose a fresh edited pack output")
    previous = json.loads((from_blend.parent / "pack.json").read_bytes())
    if (
        previous["pack_id"] != PACK_ID
        or previous["target"]["character_sha256"] != TARGET_SHA
    ):
        raise ValueError("Foreign authored module pack")
    bpy.ops.wm.open_mainfile(filepath=str(from_blend), use_scripts=False)
    source = bpy.data.objects["MeshvennScan"]
    rig = source.find_armature()
    snapshot = author.source_snapshot(source, rig)
    if snapshot != previous["target"]["source_snapshot_sha256"]:
        raise ValueError("Original body, rig or weights were changed")
    objects = [o for o in bpy.context.scene.objects if "meshvenn_workshop_module" in o]
    if len(objects) != 1:
        raise ValueError("Expected one authored module mesh")
    obj = objects[0]
    module = previous["modules"][0]
    if json.loads(obj["meshvenn_workshop_module"])["id"] != module["id"]:
        raise ValueError("Authored module identity changed")
    output.mkdir(parents=True)
    (output / "skinned").mkdir()
    (output / "attachments").mkdir()
    path = output / module["skinned"]["file"]
    author.export_module(obj, rig, path)
    doc, binary = glb.read(path)
    glb.check_rig(doc, binary, previous["target"]["joint_profile"])
    metadata = {
        k: v
        for k, v in module.items()
        if k not in ("skinned", "runtime_scene", "geometry", "appearance")
    }
    glb.module_metadata(
        path,
        {
            **metadata,
            "contract": "meshvenn.sketch.module-asset",
            "version": 1,
            "target_character_sha256": TARGET_SHA,
        },
    )
    module["skinned"]["sha256"] = glb.digest(path)
    module.pop("runtime_scene", None)
    points = [source.matrix_world @ v.co for v in obj.data.vertices]
    world = [(p.x, p.z, -p.y) for p in points]
    minimum = [min(p[i] for p in world) for i in range(3)]
    maximum = [max(p[i] for p in world) for i in range(3)]
    module["geometry"].update(
        bounds_min_m=minimum,
        bounds_max_m=maximum,
        dimensions_m=[b - a for a, b in zip(minimum, maximum)],
        triangles=sum(len(p.vertices) - 2 for p in obj.data.polygons),
    )
    previous["authoring_mode"] = "saved-mesh-reexport"
    bpy.ops.wm.save_as_mainfile(filepath=str(output / "source.blend"))
    previous["editable_source"]["sha256"] = glb.digest(output / "source.blend")
    save(output / "pack.json", previous)
    print(
        "IMAGE MODULE REEXPORT PASS: saved geometry, original rig unchanged; regenerate validation receipts"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reconstruction", type=Path)
    parser.add_argument("--from-blend", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    if bool(args.reconstruction) == bool(args.from_blend):
        parser.error("Choose reconstruction OR saved Blender source")
    if args.from_blend:
        reexport(args.from_blend.resolve(), args.output.resolve())
    else:
        run(args.reconstruction.resolve(), args.output.resolve())
