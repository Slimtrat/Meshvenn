"""Prove an exact source neck seam on an image-derived head replacement.

This is producer geometry evidence, not consumer admission or contact certification.
Only the chosen output directory is written; source assets are never saved.
"""

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[3]
TOOLS = ROOT / "extensions/meshvenn_sketch/examples/stytch_workshop"
sys.path.insert(0, str(TOOLS))
import author
import glb

TARGET_SHA = "47bcd4a8d9965584d8fca38399a2e680b6277522061c5dce7f11743b991757f0"
CUT_Z, TOP_Z = 1.45, 1.53
POSITION_TOLERANCE_M = 1e-6
# Blender re-encodes custom normals in split-normal spaces for the new mesh.
# Direct, unedited source->copy probes measure max 1.579e-4 (about .0091 deg).
# This tolerance is separate from the 1 micrometre positional seam criterion.
NORMAL_TOLERANCE = 2e-4
CONTAINMENT_MARGIN_M = 1e-4


def require(condition, message):
    if not condition:
        raise ValueError(message)


def vector_error(a, b):
    return (Vector(a) - Vector(b)).length


def weights(obj, index):
    return {
        obj.vertex_groups[g.group].name: g.weight
        for g in obj.data.vertices[index].groups
        if g.weight > 0
    }


def same_weights(a, b):
    return set(a) == set(b) and max((abs(a[k] - b[k]) for k in a), default=0) <= 1e-7


def evaluate(obj):
    bpy.context.view_layer.update()
    current = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = current.to_mesh()
    try:
        require(
            len(mesh.vertices) == len(obj.data.vertices),
            "A modifier changed source vertex correspondence",
        )
        return [current.matrix_world @ v.co for v in mesh.vertices]
    finally:
        current.to_mesh_clear()


def used_vertices(mesh, face_indices):
    return sorted({v for i in face_indices for v in mesh.polygons[i].vertices})


def compare_face_copy(
    source, destination, face_indices, normal_tolerance=NORMAL_TOLERANCE
):
    """The preview partition copies faces and corner fields in source order."""
    vertices = used_vertices(source.data, face_indices)
    mapping = {v: i for i, v in enumerate(vertices)}
    require(
        len(destination.data.vertices) == len(vertices),
        "Partition copy lost or added a vertex",
    )
    require(
        len(destination.data.polygons) == len(face_indices),
        "Partition copy lost or added a face",
    )
    require(
        len(destination.data.uv_layers) == len(source.data.uv_layers),
        "Partition UV layers changed",
    )
    max_normal = 0.0
    for old, new in mapping.items():
        require(
            vector_error(
                source.matrix_world @ source.data.vertices[old].co,
                destination.matrix_world @ destination.data.vertices[new].co,
            )
            <= POSITION_TOLERANCE_M,
            "Partition changed original coordinates",
        )
        require(
            same_weights(weights(source, old), weights(destination, new)),
            "Partition changed original weights",
        )
    for original_index, copied in zip(face_indices, destination.data.polygons):
        original = source.data.polygons[original_index]
        require(
            list(copied.vertices) == [mapping[v] for v in original.vertices],
            "Partition changed face winding/order",
        )
        require(
            copied.material_index == original.material_index
            and copied.use_smooth == original.use_smooth,
            "Partition changed source face material/smoothing",
        )
        for a, b in zip(original.loop_indices, copied.loop_indices):
            max_normal = max(
                max_normal,
                vector_error(
                    source.data.corner_normals[a].vector,
                    destination.data.corner_normals[b].vector,
                ),
            )
            for old_uv, new_uv in zip(
                source.data.uv_layers, destination.data.uv_layers
            ):
                require(
                    vector_error(old_uv.data[a].uv, new_uv.data[b].uv) <= 1e-7,
                    "Partition changed corner UVs",
                )
    require(
        max_normal <= normal_tolerance,
        f"Partition changed source corner normals {source.name}->{destination.name}: {max_normal:.9g} > {normal_tolerance}",
    )
    return max_normal


def ray_inside(tree, point, direction):
    """Bounded parity test, independent of surface winding."""
    direction = Vector(direction).normalized()
    origin = Vector(point)
    hits = 0
    for _ in range(256):
        hit, _, _, distance = tree.ray_cast(origin, direction, 100.0)
        if hit is None:
            return bool(hits % 2)
        require(
            math.isfinite(distance) and distance >= 0,
            "Invalid containment ray intersection",
        )
        hits += 1
        origin = hit + direction * 1e-6
    raise ValueError("Containment ray exceeded its bounded intersection budget")


def probes():
    result = [("rest", ())]
    for name in ("head", "neck"):
        for axis in range(3):
            for sign in (-1, 1):
                result.append(
                    (
                        f"{name}-{'XYZ'[axis]}-{sign * 45:+d}",
                        ((name, axis, sign * math.pi / 4),),
                    )
                )
    for head_sign in (-1, 1):
        for neck_sign in (-1, 1):
            for axis in (0, 2):
                result.append(
                    (
                        f"combined-{'XYZ'[axis]}-head{head_sign:+d}-neck{neck_sign:+d}",
                        (
                            ("head", axis, head_sign * math.pi / 4),
                            ("neck", axis, neck_sign * math.pi / 4),
                        ),
                    )
                )
    return result


def run(folder, report, negative_weights=False, negative_offset=False, module_id=None):
    pack = json.loads((folder / "pack.json").read_bytes())
    reference_folder = ROOT / "example/v2/modular/StytchDummyClothJoints"
    require(
        pack["target"]["character_sha256"]
        == TARGET_SHA
        == glb.digest(reference_folder / "character.glb"),
        "Head pack has a foreign reference character",
    )
    require(
        pack["target"]["source_sha256"]
        == glb.digest(reference_folder / "source.blend"),
        "Reference Blender bytes changed",
    )
    definition = [m for m in pack["modules"] if m.get("replaces_region") == "head" and (module_id is None or m["id"]==module_id)]
    require(len(definition) == 1, "Expected one complete head replacement")
    definition = definition[0]
    require(
        definition["category"] == "replacement"
        and definition["owner_region"] == "head",
        "Head is only an accessory",
    )
    seam = definition["reference_seam"]
    require(
        seam["cut_z"] == CUT_Z and seam["top_z"] == TOP_Z, "Undeclared head cut planes"
    )
    record = definition["skinned"]
    require(
        record["file"] == "skinned/" + definition["id"] + ".glb",
        "Foreign head GLB route",
    )
    require(record["sha256"] == glb.digest(folder / record["file"]), "Head GLB changed")
    doc, binary = glb.read(folder / record["file"])
    require(
        len(doc["meshes"]) == len(doc["skins"]) == 1 and not doc.get("animations"),
        "Unexpected rig/body in head module",
    )
    glb.check_rig(doc, binary, pack["target"]["joint_profile"])
    report.update(
        target_character_sha256=TARGET_SHA,
        source_blend_sha256=glb.digest(folder / "source.blend"),
        module_glb_sha256=record["sha256"],
        module_id=definition["id"],
    )
    bpy.ops.wm.open_mainfile(filepath=str(folder / "source.blend"), use_scripts=False)
    source = bpy.data.objects["MeshvennScan"]
    rig = source.find_armature()
    require(rig is not None, "Missing original reference rig")
    snapshot = author.source_snapshot(source, rig)
    require(
        snapshot == pack["target"]["source_snapshot_sha256"], "Source snapshot changed"
    )
    # Compare against the actual immutable saved source, not a self-reported hash.
    with bpy.data.libraries.load(
        str(reference_folder / "source.blend"), link=False
    ) as (_, loaded):
        loaded.objects = ["MeshvennScan"]
    original = loaded.objects[0]
    require(
        original is not None and original.find_armature() is not None,
        "Cannot inspect frozen original source",
    )
    require(
        snapshot == author.source_snapshot(original, original.find_armature()),
        "Original body/weights/rests differ",
    )
    require(
        len(source.data.polygons) == len(original.data.polygons),
        "Original source topology changed",
    )
    original_normal_error = compare_face_copy(
        original, source, list(range(len(original.data.polygons)))
    )
    require(original_normal_error <= 1e-7, "The original source custom normals changed")
    original_spec = json.loads((reference_folder / "authoring.json").read_bytes())
    owners = original_spec["ownership"][source.name]
    require(len(owners) == len(source.data.polygons), "Face ownership count changed")
    body = [i for i, owner in enumerate(owners) if owner == "body-core"]
    head = [i for i in body if source.data.polygons[i].center.z >= CUT_Z]
    torso = [i for i in body if source.data.polygons[i].center.z < CUT_Z]
    collar = [i for i in head if source.data.polygons[i].center.z < TOP_Z]
    upper_removed = [i for i in head if source.data.polygons[i].center.z >= TOP_Z]
    require(
        set(head).isdisjoint(torso) and set(head) | set(torso) == set(body),
        "Head/torso ownership lost or doubled a face",
    )
    require(
        len(collar) == 481 and seam["source_face_indices"] == collar,
        "Collar is not the exact frozen source face band",
    )
    low = sorted(
        set(used_vertices(source.data, head)) & set(used_vertices(source.data, torso))
    )
    high = sorted(
        set(used_vertices(source.data, collar))
        & set(used_vertices(source.data, upper_removed))
    )
    require(
        len(low) == 40
        and len(high) == 27
        and seam["lower_source_vertices"] == low
        and seam["upper_source_vertices"] == high,
        "Head boundary correspondence changed",
    )
    nodes = pack["target"]["region_nodes"]
    require(
        nodes["head"] != nodes["body-core"],
        "Head replacement would hide the whole torso",
    )
    partition_normal_error = max(
        compare_face_copy(source, bpy.data.objects[nodes["head"]], head),
        compare_face_copy(source, bpy.data.objects[nodes["body-core"]], torso),
    )
    other_normal_error = 0.0
    for region in ("left-arm", "right-arm", "left-leg", "right-leg"):
        other_normal_error = max(
            other_normal_error,
            compare_face_copy(
                source,
                bpy.data.objects[nodes[region]],
                [i for i, o in enumerate(owners) if o == region],
                normal_tolerance=2e-3,
            ),
        )
    candidates = [
        o
        for o in bpy.context.scene.objects
        if "meshvenn_workshop_module" in o
        and json.loads(o["meshvenn_workshop_module"])["id"] == definition["id"]
    ]
    require(len(candidates) == 1, "Missing or ambiguous saved head mesh")
    module = candidates[0]
    require(
        module.find_armature() == rig
        and len(module.modifiers) == 1
        and module.modifiers[0].type == "ARMATURE",
        "Head does not use exactly the original native rig",
    )
    mapping = {int(k): int(v) for k, v in seam["source_to_module_vertices"].items()}
    nv, nf = seam["generated_vertex_count"], seam["generated_face_count"]
    require(
        type(nv) is int
        and type(nf) is int
        and 0 < nv < len(module.data.vertices)
        and 0 < nf < len(module.data.polygons),
        "Invalid generated/collar index bounds",
    )
    require(
        set(mapping) == set(used_vertices(source.data, collar))
        and len(set(mapping.values())) == len(mapping),
        "Missing or ambiguous copied-collar correspondence",
    )
    require(
        set(mapping.values())
        == set(seam["collar_vertex_indices"])
        == set(range(nv, len(module.data.vertices))),
        "Copied collar has undeclared extra vertices",
    )
    require(
        len(module.data.polygons) == nf + len(collar),
        "Copied collar has undeclared extra faces",
    )
    max_normal = 0.0
    for old, new in mapping.items():
        require(
            vector_error(
                source.matrix_world @ source.data.vertices[old].co,
                module.matrix_world @ module.data.vertices[new].co,
            )
            <= POSITION_TOLERANCE_M,
            "Copied collar coordinate differs from source",
        )
        require(
            same_weights(weights(source, old), weights(module, new)),
            "Copied collar weights differ from source",
        )
    require(
        len(module.data.uv_layers) == len(source.data.uv_layers),
        "Copied collar UV layer count changed",
    )
    for original_index, copied in zip(collar, list(module.data.polygons)[nf:]):
        original_face = source.data.polygons[original_index]
        require(
            list(copied.vertices) == [mapping[v] for v in original_face.vertices],
            "Copied collar face order/winding changed",
        )
        require(
            copied.use_smooth == original_face.use_smooth,
            "Copied collar face smoothing changed",
        )
        for a, b in zip(original_face.loop_indices, copied.loop_indices):
            max_normal = max(
                max_normal,
                vector_error(
                    source.data.corner_normals[a].vector,
                    module.data.corner_normals[b].vector,
                ),
            )
            for original_uv, copied_uv in zip(
                source.data.uv_layers, module.data.uv_layers
            ):
                require(
                    vector_error(original_uv.data[a].uv, copied_uv.data[b].uv) <= 1e-7,
                    "Copied collar corner UV changed",
                )
    require(max_normal <= NORMAL_TOLERANCE, "Copied collar custom normals changed")
    for i in range(nv):
        require(
            same_weights(weights(module, i), {"head": 1.0}),
            "Generated head blob is not rigid on the head bone",
        )
    for i in high:
        require(
            same_weights(weights(source, i), {"head": 1.0}),
            "Upper source collar no longer follows the same rigid head transform",
        )
    faces = [tuple(f.vertices) for f in list(module.data.polygons)[:nf]]
    require(
        all(all(0 <= i < nv for i in f) for f in faces),
        "Generated head uses collar indices",
    )
    edges = Counter(
        tuple(sorted((a, b))) for f in faces for a, b in zip(f, f[1:] + f[:1])
    )
    require(edges and set(edges.values()) == {2}, "Generated head blob is not closed")
    points = [module.matrix_world @ module.data.vertices[i].co for i in range(nv)]
    tree = BVHTree.FromPolygons(points, faces)
    distances = []
    for old in high:
        point = source.matrix_world @ source.data.vertices[old].co
        _, _, _, distance = tree.find_nearest(point)
        require(
            distance is not None and math.isfinite(distance),
            "No generated surface near upper collar",
        )
        votes = [
            ray_inside(tree, point, d)
            for d in ((1.0, 0.137, 0.251), (-0.111, 1.0, 0.173), (0.217, 0.331, 1.0))
        ]
        require(
            all(votes) and distance >= CONTAINMENT_MARGIN_M,
            "Upper copied collar leaves or grazes the generated head blob",
        )
        distances.append(distance)
    report.update(
        source_face_count=len(owners),
        original_body_core_faces=len(body),
        head_faces=len(head),
        torso_faces=len(torso),
        copied_collar_faces=len(collar),
        lower_boundary_vertices=len(low),
        upper_boundary_vertices=len(high),
        partition_exact=True,
        source_face_union_exact=True,
        other_four_regions_preserved=True,
        other_region_corner_normal_direction_tolerance=2e-3,
        other_region_corner_normal_max_error=other_normal_error,
        original_corner_normal_max_error=original_normal_error,
        corner_normal_direction_tolerance=NORMAL_TOLERANCE,
        copied_corner_normal_max_error=max_normal,
        partition_corner_normal_max_error=partition_normal_error,
        upper_collar_contained_vertices=len(high),
        upper_collar_min_margin_m=min(distances),
        upper_collar_rigid_head_identity=True,
        head_face_indices_sha256=hashlib.sha256(
            json.dumps(head, separators=(",", ":")).encode()
        ).hexdigest(),
    )
    # Inject after exact rest-data checks: wrong weights can look perfect at rest.
    if negative_weights:
        first = mapping[low[0]]
        for group in module.vertex_groups:
            group.remove([first])
        module.vertex_groups.get("head").add([first], 1.0, "REPLACE")
    if negative_offset:
        for i in seam["collar_vertex_indices"]:
            module.data.vertices[i].co.x += 0.01
        module.data.update()
    source.hide_set(False)
    source.hide_viewport = False
    module.hide_set(False)
    module.hide_viewport = False
    pose_reports = []
    try:
        for name, changes in probes():
            for bone in rig.pose.bones:
                bone.matrix_basis.identity()
                bone.rotation_mode = "XYZ"
            for bone_name, axis, angle in changes:
                rig.pose.bones[bone_name].rotation_euler[axis] = angle
            expected, actual = evaluate(source), evaluate(module)
            low_gap = max(vector_error(expected[i], actual[mapping[i]]) for i in low)
            high_gap = max(vector_error(expected[i], actual[mapping[i]]) for i in high)
            pose_reports.append(
                dict(
                    id=name,
                    lower_seam_max_gap_m=low_gap,
                    upper_copied_seam_max_gap_m=high_gap,
                )
            )
    finally:
        for bone in rig.pose.bones:
            bone.matrix_basis.identity()
        bpy.context.view_layer.update()
    report["pose_probes"] = pose_reports
    report["max_lower_seam_gap_m"] = max(
        p["lower_seam_max_gap_m"] for p in pose_reports
    )
    report["max_upper_copied_seam_gap_m"] = max(
        p["upper_copied_seam_max_gap_m"] for p in pose_reports
    )
    require(
        author.source_snapshot(source, rig) == snapshot,
        "Testing altered the original source",
    )
    require(
        max(report["max_lower_seam_gap_m"], report["max_upper_copied_seam_gap_m"])
        <= POSITION_TOLERANCE_M,
        "Copied head seam diverged under the actual head/neck poses",
    )
    report["source_preserved"] = True
    report["passed"] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--module-id")
    negatives = parser.add_mutually_exclusive_group()
    negatives.add_argument("--negative-weights", action="store_true")
    negatives.add_argument("--negative-offset", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    folder, output = args.pack.resolve(), args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    report = dict(
        schema_version=1,
        passed=False,
        verification_status="unknown",
        consumer_admission=False,
        cut_z=CUT_Z,
        top_z=TOP_Z,
        seam_tolerance_m=POSITION_TOLERANCE_M,
        upper_containment_margin_m=CONTAINMENT_MARGIN_M,
        synthetic_negative_weights=args.negative_weights,
        synthetic_negative_offset=args.negative_offset,
        scope="Exact source-owned preview partition and copied-collar correspondence under 21 explicit head/neck probes; rest containment plus equal rigid-head transform only, not universal pose, GPU, physics or consumer evidence",
    )
    error = None
    try:
        run(folder, report, args.negative_weights, args.negative_offset, args.module_id)
    except Exception as exc:
        error = exc
        report["error"] = f"{type(exc).__name__}: {exc}"
    (output / "character-partition.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    if error is not None:
        raise error
    print(
        "CHARACTER PARTITION PASS: exact neck band, 21 real head/neck poses, stable copied lower seam and contained upper seam"
    )


if __name__ == "__main__":
    main()
