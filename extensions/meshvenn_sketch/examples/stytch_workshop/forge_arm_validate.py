"""Check real Forge arm GLB closed geometry, native poses and source preservation."""

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector
from mathutils.kdtree import KDTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import author
import glb


def distance(first, second):
    tree = KDTree(len(second))
    for i, p in enumerate(second):
        tree.insert(p, i)
    tree.balance()
    return max(tree.find(p)[2] for p in first)


def run(folder):
    pack = json.loads((folder / "pack.json").read_bytes())
    spec = pack["modules"][0]
    bpy.ops.wm.open_mainfile(filepath=str(folder / "source.blend"), use_scripts=False)
    source = bpy.data.objects["MeshvennScan"]
    rig = source.find_armature()
    assert (
        author.source_snapshot(source, rig) == pack["target"]["source_snapshot_sha256"]
    )
    obj = next(o for o in bpy.context.scene.objects if "meshvenn_workshop_module" in o)
    edges = Counter(
        tuple(sorted((a, b)))
        for face in obj.data.polygons
        for a, b in zip(
            tuple(face.vertices), tuple(face.vertices)[1:] + tuple(face.vertices)[:1]
        )
    )
    assert set(edges.values()) == {2}, "Forge arm parts must be closed image-derived shells"
    assert set(obj.vertex_groups.keys()) == {"upper_arm.R","forearm.R","hand.R"}
    for vertex in obj.data.vertices:
        assert len(vertex.groups) == 1 and abs(vertex.groups[0].weight - 1.0) < 1e-6
    assert len(obj.data.uv_layers) == 1
    assert all(math.isfinite(x) for v in obj.data.vertices for x in v.co)
    doc, binary = glb.read(folder / spec["skinned"]["file"])
    assert glb.digest(folder / spec["skinned"]["file"]) == spec["skinned"]["sha256"]
    glb.check_rig(doc, binary, pack["target"]["joint_profile"])
    assert len(doc["meshes"]) == len(doc["skins"]) == 1 and not doc.get("animations")
    assert len(doc["materials"]) == 1 and doc["materials"][0][
        "pbrMetallicRoughness"
    ].get("baseColorTexture")
    assert len(doc["skins"][0]["joints"]) == 18
    inverse = [
        Matrix([v[i : i + 4] for i in range(0, 16, 4)]).transposed()
        for v in glb.values(doc, binary, doc["skins"][0]["inverseBindMatrices"])
    ]
    skin = doc["skins"][0]
    names = [doc["nodes"][i]["name"] for i in skin["joints"]]
    worlds = glb.worlds(doc)
    convert = Matrix.Rotation(-math.pi / 2, 4, "X")

    def raw(posed=False):
        output = []
        for p in doc["meshes"][0]["primitives"]:
            attr = p["attributes"]
            positions = glb.values(doc, binary, attr["POSITION"])
            joints = glb.values(doc, binary, attr["JOINTS_0"])
            weights = glb.values(doc, binary, attr["WEIGHTS_0"])
            for point, js, ws in zip(positions, joints, weights):
                result = Vector()
                for j, w in zip(js, ws):
                    if w:
                        world = (
                            convert @ rig.matrix_world @ rig.pose.bones[names[j]].matrix
                            if posed
                            else worlds[skin["joints"][j]]
                        )
                        result += ((world @ inverse[j]) @ Vector(point)) * w
                output.append(result)
        return output

    def evaluated(item):
        bpy.context.view_layer.update()
        evaluated = item.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = evaluated.to_mesh()
        try:
            return [convert @ evaluated.matrix_world @ v.co for v in mesh.vertices]
        finally:
            evaluated.to_mesh_clear()

    errors = []
    expected = evaluated(obj)
    actual = raw()
    errors.append(max(distance(expected, actual), distance(actual, expected)))
    probes = 0
    for name in ("upper_arm.R","forearm.R","hand.R"):
        bone=rig.pose.bones[name];bone.rotation_mode="XYZ"
        for axis in range(3):
            for angle in (-90,-45,45,90):
                bone.rotation_euler[axis]=math.radians(angle)
                expected=evaluated(obj);actual=raw(posed=True)
                errors.append(max(distance(expected,actual),distance(actual,expected)));probes+=1
            bone.rotation_euler[axis]=0.
    bpy.context.view_layer.update()
    before = set(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(
        filepath=str(folder / spec["skinned"]["file"]), disable_bone_shape=True
    )
    meshes = [o for o in set(bpy.context.scene.objects) - before if o.type == "MESH"]
    assert len(meshes) == 1 and len(meshes[0].find_armature().data.bones) == 18
    imported = evaluated(meshes[0])
    expected = evaluated(obj)
    reimport = max(distance(imported, expected), distance(expected, imported))
    assert max(errors) < 1e-5 and reimport < 1e-5
    assert (
        author.source_snapshot(source, rig) == pack["target"]["source_snapshot_sha256"]
    )
    report = dict(
        schema_version=1,
        source_preserved=True,
        editable_source_sha256=glb.digest(folder / "source.blend"),
        target_character_sha256=pack["target"]["character_sha256"],
        modules=[
            dict(
                id=spec["id"],
                triangles=spec["geometry"]["triangles"],
                primitives=1,
                pose_probes=probes,
                max_source_raw_error_m=max(errors),
                reimport_error_m=reimport,
                closed_shell=True,
            )
        ],
        total_triangles=spec["geometry"]["triangles"],
        native_fit=pack["fit"],
        scope="Producer source/raw/reimport fidelity and rigid-segment arm poses only; artistic, contact, consumer and physics qualification separate",
    )
    (folder / "validation.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(
        "FORGE ARM VALIDATION PASS",
        probes,
        "native pose probes",
        max(errors),
        reimport,
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", type=Path, required=True)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    run(a.pack.resolve())
