"""Celestial porcelain data/material adapter; the frozen prior head author stays unchanged."""

import argparse
import json
from pathlib import Path
import shutil
import sys
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import author
import glb
from celestial_head_shading import smooth_source_normals
from head_author import run as fit_native_head


def save(path, value):
    path.write_text(
        json.dumps(value, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def run(reconstruction, output):
    if output.exists():
        raise FileExistsError("Choose a fresh celestial pack output")
    stage = output.with_name(output.name + "-native-staging")
    fit_native_head(reconstruction, stage)
    pack = json.loads((stage / "pack.json").read_bytes())
    module = pack["modules"][0]
    module["id"] = "celestial-head-imagegen-v1"
    module["label"] = "Tete Celeste porcelaine"
    module["set_id"] = "celestial-v1"
    module["set_bonus"] = None
    module["gameplay_stats"] = None
    obj = next(o for o in bpy.context.scene.objects if "meshvenn_workshop_module" in o)
    obj.name = module["id"]
    obj.data.name = module["id"] + ".Mesh"
    metadata = {
        k: v
        for k, v in module.items()
        if k not in ("skinned", "appearance", "geometry", "runtime_scene")
    }
    obj["meshvenn_workshop_module"] = json.dumps(metadata, sort_keys=True)
    # The new porcelain silhouette is broader than the rag-doll recipe.
    # Compact its transverse span without sacrificing the exact native collar.
    source = bpy.data.objects["MeshvennScan"]
    rig = source.find_armature()
    center = (
        source.matrix_world.inverted()
        @ rig.matrix_world
        @ rig.data.bones["head"].head_local
    )
    span = max(
        max(v.co[i] for v in obj.data.vertices)
        - min(v.co[i] for v in obj.data.vertices)
        for i in (0, 1)
    )
    ratio = min(1.0, 0.48 / span)
    for vertex in obj.data.vertices:
        vertex.co.x = center.x + (vertex.co.x - center.x) * ratio
        vertex.co.y = center.y + (vertex.co.y - center.y) * ratio
    obj.data.update()
    from head_author import ROOT

    spec = json.loads(
        (ROOT / "example/v2/modular/StytchDummyClothJoints/authoring.json").read_bytes()
    )
    low = set()
    high = set()
    for face, owner in zip(source.data.polygons, spec["ownership"][source.name]):
        if owner != "body-core":
            continue
        z = sum(
            (source.matrix_world @ source.data.vertices[v].co).z for v in face.vertices
        ) / len(face.vertices)
        if 1.45 <= z < 1.53:
            low.update(face.vertices)
        elif z >= 1.53:
            high.update(face.vertices)
    tree = BVHTree.FromPolygons(
        [v.co for v in obj.data.vertices],
        [tuple(f.vertices) for f in obj.data.polygons],
    )
    margins = []
    for index in sorted(low & high):
        point = source.matrix_world @ source.data.vertices[index].co
        q, n, _, distance = tree.find_nearest(point)
        margins.append(distance if (point - q).dot(n) < 0 else -distance)
    if len(margins) != 27 or min(margins) < 0.001:
        raise ValueError("Compact celestial head does not cover original collar seam")
    pack["fit"].update(
        porcelain_transverse_fit_ratio=ratio,
        collar_seam_min_inside_margin_m=min(margins),
        collar_seam_signed_margins_m=margins,
    )
    world = [(v.co.x, v.co.z, -v.co.y) for v in obj.data.vertices]
    minimum = [min(p[i] for p in world) for i in range(3)]
    maximum = [max(p[i] for p in world) for i in range(3)]
    module["geometry"].update(
        bounds_min_m=minimum,
        bounds_max_m=maximum,
        dimensions_m=[b - a for a, b in zip(minimum, maximum)],
    )
    material = obj.data.materials[0]
    material.name = "Celestial glazed porcelain"
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value = 0.25
    shader.inputs["Metallic"].default_value = 0.0
    shader.inputs["Coat Weight"].default_value = 0.32
    shader.inputs["Coat Roughness"].default_value = 0.16
    tex = material.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(
        str(reconstruction / "emission-atlas.png"), check_existing=False
    )
    tex.image.pack()
    material.node_tree.links.new(tex.outputs["Color"], shader.inputs["Emission Color"])
    shader.inputs["Emission Strength"].default_value = 0.35
    module["appearance"]["authored_normals"] = smooth_source_normals(obj)
    source = bpy.data.objects["MeshvennScan"]
    rig = source.find_armature()
    if author.source_snapshot(source, rig) != pack["target"]["source_snapshot_sha256"]:
        raise ValueError("Original native source changed")
    output.mkdir(parents=True)
    (output / "skinned").mkdir()
    (output / "attachments").mkdir()
    path = output / "skinned" / (module["id"] + ".glb")
    author.export_module(obj, rig, path)
    doc, binary = glb.read(path)
    glb.check_rig(doc, binary, pack["target"]["joint_profile"])
    if (
        len(doc["meshes"]) != 1
        or len(doc["skins"]) != 1
        or len(doc["materials"]) != 1
        or doc.get("animations")
    ):
        raise ValueError("Invalid celestial head GLB")
    glb.module_metadata(
        path,
        {
            **metadata,
            "contract": "meshvenn.sketch.module-asset",
            "version": 1,
            "target_character_sha256": pack["target"]["character_sha256"],
        },
    )
    module["skinned"].update(
        file=path.relative_to(output).as_posix(), sha256=glb.digest(path)
    )
    generation = json.loads((reconstruction / "generation.json").read_bytes())
    module["appearance"]["emission"] = generation["emission"]
    pack["pack_id"] = "stytch-celestial-head-v1"
    pack["design_family"] = "celestial-porcelain-v1"
    pack["set_id"] = "celestial-v1"
    pack["set_bonus"] = None
    for name in ("projection-atlas.png", "emission-atlas.png", "generation.json"):
        shutil.copyfile(reconstruction / name, output / name)
    shutil.copytree(reconstruction / "masks", output / "reconstruction-masks")
    bpy.ops.wm.save_as_mainfile(filepath=str(output / "source.blend"))
    pack["editable_source"]["sha256"] = glb.digest(output / "source.blend")
    save(output / "pack.json", pack)
    print(
        "CELESTIAL HEAD AUTHOR PASS",
        module["geometry"]["triangles"],
        "triangles",
        module["skinned"]["sha256"],
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reconstruction", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    run(a.reconstruction.resolve(), a.output.resolve())
