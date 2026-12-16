"""Fit two image-derived whole legs on the immutable latest dummy rig."""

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

TARGET_SHA = "47bcd4a8d9965584d8fca38399a2e680b6277522061c5dce7f11743b991757f0"


def save(path, data):
    Path(path).write_text(
        json.dumps(data, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def run(reconstruction, output):
    if output.exists():
        raise FileExistsError("Choose a fresh authored legs directory")
    target_folder = ROOT / "example/v2/modular/StytchDummyClothJoints"
    if glb.digest(target_folder / "character.glb") != TARGET_SHA:
        raise ValueError("Foreign dummy source")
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
    base = min((source.matrix_world @ v.co).z for v in source.data.vertices)
    reference, binary = glb.read(target_folder / "character.glb")
    profile = glb.joint_profile(reference, binary)
    output.mkdir(parents=True)
    (output / "skinned").mkdir()
    (output / "atlases").mkdir()
    (output / "reconstruction-masks").mkdir()
    target = dict(
        character_sha256=TARGET_SHA,
        source_sha256=glb.digest(target_folder / "source.blend"),
        coordinates=spec["coordinates"],
        sockets=spec["sockets"],
        joint_profile=profile,
        source_snapshot_sha256=snapshot,
        region_nodes=regions,
    )
    collection = bpy.data.collections.new("ImageGen MeshVenn leg modules")
    bpy.context.scene.collection.children.link(collection)
    records = []
    generations = {}
    objects = []
    for reconstruction, side, id, label in (
        (reconstruction,"L","forge-boot-l-imagegen-v1","Jambe Forge acier et cuivre"),
    ):
        data = json.loads((reconstruction / "mesh.json").read_bytes())
        generation = json.loads((reconstruction / "generation.json").read_bytes())
        if generation["verification_status"] != "unknown" or any(
            v["camera_verified"] for v in generation["views"]
        ):
            raise ValueError("Nominal cameras cannot be certified")
        a, b, c = (joints[n + "." + side] for n in ("thigh", "shin", "foot"))
        # Pixel stations are declared fitting landmarks, not a calibrated reconstruction claim.
        hip_z, knee_z, ankle_z, sole_z = data["source_anchors_z_px"]
        width_scale = .00085
        depth_scale = .00085

        def fit(p):
            x, y, z = p
            if z >= knee_z:
                center = b.lerp(a, (z - knee_z) / (hip_z - knee_z))
            elif z >= ankle_z:
                center = c.lerp(b, (z - ankle_z) / (knee_z - ankle_z))
            else:
                center = Vector(
                    (c.x, c.y, base + (z - sole_z) * (c.z - base) / (ankle_z - sole_z))
                )
            line=data["source_centerline"]
            if z>=knee_z:
                t=(z-knee_z)/(hip_z-knee_z);first,last=line[1],line[0]
            elif z>=ankle_z:
                t=(z-ankle_z)/(knee_z-ankle_z);first,last=line[2],line[1]
            else:t=0.;first=last=line[2]
            center_x=first[0]+(last[0]-first[0])*t
            center_y=first[1]+(last[1]-first[1])*t
            return center + Vector(((x-center_x)*width_scale,(y-center_y)*depth_scale,0))

        model = SimpleNamespace(vertices=[], faces=[], bones=[], materials=[], uvs=[])
        floor_offset = 0.0
        for part in data["parts"]:
            vertices = [fit(p) for p in part["vertices"]]
            if part["bone"] == "foot":
                floor_offset = base - min(p.z for p in vertices)
                vertices = [p + Vector((0, 0, floor_offset)) for p in vertices]
            offset = len(model.vertices)
            model.vertices.extend(tuple(p) for p in vertices)
            model.bones.extend([part["bone"] + "." + side] * len(vertices))
            model.faces.extend(tuple(offset + i for i in f) for f in part["faces"])
            model.materials.extend([0] * len(part["faces"]))
            model.uvs.extend(part["uvs"])
        atlas = output / "atlases" / (id + ".png")
        shutil.copy2(reconstruction / "projection-atlas.png", atlas)
        albedo = {**generation["atlas"], "file": atlas.relative_to(output).as_posix()}
        region = "left-leg" if side == "L" else "right-leg"
        module = dict(
            id=id,
            label=label,
            category="replacement",
            family="body",
            style_set_id="forge-v1",
            gameplay_bonus=None,
            parent_joint="thigh." + side,
            owner_region=region,
            replaces_region=region,
            socket_id=None,
            consumer_mount=None,
            native_chain=[n + "." + side for n in ("thigh", "shin", "foot")],
            compatibility=dict(
                exclusive_region=region,
                normalization="inherit-once",
                physical_contact_qualified=False,
            ),
            design_intent=dict(implemented_gameplay=False),
            appearance=dict(albedo=albedo),
            model=model,
        )
        mat = bpy.data.materials.new(label + " projected source colors")
        mat.use_nodes = True
        principled = mat.node_tree.nodes.get("Principled BSDF")
        principled.inputs["Roughness"].default_value = 0.4
        principled.inputs["Metallic"].default_value = 0.65
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(atlas), check_existing=False)
        tex.image.pack()
        mat.node_tree.links.new(tex.outputs["Color"], principled.inputs["Base Color"])
        obj = author.create(module, source, rig, [mat], collection)
        objects.append(obj)
        path = output / "skinned" / (id + ".glb")
        author.export_module(obj, rig, path)
        doc, binary = glb.read(path)
        glb.check_rig(doc, binary, profile)
        if len(doc["meshes"]) != 1 or len(doc["skins"]) != 1 or doc.get("animations"):
            raise ValueError("Invalid leg-only export")
        glb.module_metadata(
            path,
            {
                **module,
                "contract": "meshvenn.sketch.module-asset",
                "version": 1,
                "target_character_sha256": TARGET_SHA,
            },
        )
        world = [(p[0], p[2], -p[1]) for p in model.vertices]
        low = [min(p[i] for p in world) for i in range(3)]
        high = [max(p[i] for p in world) for i in range(3)]
        records.append(
            {
                **module,
                "skinned": dict(
                    file=path.relative_to(output).as_posix(),
                    sha256=glb.digest(path),
                    binding="reuse-native-skin-by-name",
                    deform_bones=module["native_chain"],
                ),
                "geometry": dict(
                    frame="normalized-gltf-world-rest",
                    bounds_min_m=low,
                    bounds_max_m=high,
                    dimensions_m=[b - a for a, b in zip(low, high)],
                    triangles=sum(len(f) - 2 for f in model.faces),
                    primitives=1,
                    mass_kg=None,
                    collision_shape=None,
                ),
                "fit": dict(
                    source_stations_z_px=data["source_anchors_z_px"],
                    native_joint_heads_m=[list(v) for v in (a, b, c)],
                    source_native_sole_m=base,
                    actual_module_sole_m=low[1],
                    foot_floor_offset_m=floor_offset,
                    transverse_scale_m_per_px=width_scale,
                    depth_scale_m_per_px=depth_scale,
                ),
            }
        )
        generation["atlas"] = albedo
        generations[id] = generation
        shutil.copytree(reconstruction / "masks", output / "reconstruction-masks" / id)
        obj.hide_render = True
        obj.hide_set(True)
    if author.source_snapshot(source, rig) != snapshot:
        raise ValueError("Native body, rig or source weights changed")
    for obj in objects:
        obj.hide_render = False
        obj.hide_set(False)
    for region, name in regions.items():
        bpy.data.objects[name].hide_render = region == "left-leg"
        bpy.data.objects[name].hide_set(region == "left-leg")
    source.hide_render = True
    source.hide_set(True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output / "source.blend"))
    manifest = dict(
        contract="meshvenn.sketch.module-pack",
        version=1,
        pack_id="stytch-forge-leg-v1",
        style_set_id="forge-v1",
        gameplay_bonus=None,
        target=target,
        modules=records,
        authoring_mode="imagegen-alpha-native-visual-hull",
        verification_status="unknown",
        editable_source=dict(
            file="source.blend", sha256=glb.digest(output / "source.blend")
        ),
    )
    save(output / "pack.json", manifest)
    save(
        output / "generation.json",
        dict(schema_version=1, verification_status="unknown", modules=generations),
    )
    print(
        "FORGE LEG AUTHOR PASS",
        [
            (m["id"], m["geometry"]["triangles"], m["fit"]["actual_module_sole_m"])
            for m in records
        ],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reconstruction", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    run(a.reconstruction.resolve(), a.output.resolve())
