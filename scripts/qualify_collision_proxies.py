"""Independent exact-source, fit, bend and source-free collision-sidecar checks."""

import argparse
import json
from pathlib import Path
import shutil
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.collision_source import (
    ASSET_SHA,
    BLEND_SHA,
    BONE_REGIONS,
    POLICY,
    AXES,
    read_fixture,
    source_mesh,
    dump,
    offset_matrix,
)
from meshvenn_collision import digest, load_verified, select_present
from scripts.audit_cloth_replay import evaluated_native
from scripts.cloth_replay_math import lbs, summary
from scripts.author_stytch_doll import source_snapshot
from meshvenn_humanoid.blender.source import weights as source_weights


def cases():
    yield "rest", {}
    for stem, axis, angles in (
        ("upper_arm", "Z", (45, 90)),
        ("forearm", "Z", (45, 90)),
        ("thigh", "X", (45, 90)),
        ("shin", "X", (45, 90)),
        ("foot", "X", (30, 60)),
    ):
        for side in ("L", "R"):
            for angle in angles:
                yield f"{stem}.{side}-{angle}", {f"{stem}.{side}": (axis, angle)}
    yield "compound", {
        "forearm.L": ("Z", 90),
        "upper_arm.R": ("Z", 45),
        "thigh.L": ("X", 45),
        "shin.L": ("X", 90),
    }


def global_pose(raw, rotations):
    world = []
    for i, name in enumerate(raw["names"]):
        m = raw["local"][i].copy()
        if name in rotations:
            axis, angle = rotations[name]
            m = m @ Matrix.Rotation(np.radians(angle), 4, axis)
        parent = raw["parents"][i]
        world.append(world[parent] @ m if parent >= 0 else m)
    return world


def topology(hull):
    edges = {}
    for triangle in hull.simplices:
        for a, b in zip(triangle, np.roll(triangle, -1)):
            key = tuple(sorted((int(a), int(b))))
            edges[key] = edges.get(key, 0) + 1
    passed = (
        all(count == 2 for count in edges.values())
        and len(hull.vertices) - len(edges) + len(hull.simplices) == 2
    )
    if not passed or hull.volume <= 0:
        raise ValueError("Geometry tool did not produce a closed positive-volume hull")
    return {
        "vertices": len(hull.vertices),
        "triangles": len(hull.simplices),
        "edges": len(edges),
        "closed_convex_hull": passed,
        "volume_native_cubed": float(hull.volume),
    }


def union_gap(points, data, world, raw, scale):
    locals_by_name, inside = {}, np.zeros(len(points), dtype=bool)
    for name, entry in data.items():
        inv = np.linalg.inv(np.array(world[raw["indices"][name]] @ entry["offset"]))
        local = (inv @ np.column_stack((points, np.ones(len(points)))).T).T[:, :3]
        equations = entry["hull"].equations
        inside |= np.max(local @ equations[:, :3].T + equations[:, 3], axis=1) <= 1e-8
        locals_by_name[name] = local
    gaps = np.zeros(len(points))
    for i in np.flatnonzero(~inside):
        gaps[i] = (
            min(
                entry["tree"].find_nearest(Vector(locals_by_name[name][i]))[3]
                for name, entry in data.items()
            )
            * scale
        )
    return {
        "outside_vertices_above_1mm": int(np.count_nonzero(gaps > 0.001)),
        "skin_gap_m": summary(gaps),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--fixture",
        type=Path,
        default=ROOT / "example/v2/modular/StytchDollDistalChains",
    )
    p.add_argument("--bundle", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--geometry-deps", type=Path)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    if a.geometry_deps:
        sys.path.insert(0, str(a.geometry_deps.resolve(strict=True)))
    from scipy.spatial import ConvexHull

    a.output.mkdir(parents=True, exist_ok=False)
    dump(a.output / "budget.json", POLICY)
    raw = read_fixture(a.fixture)
    delivery = json.loads((a.bundle / "delivery.json").read_text("utf-8"))
    doc = load_verified(
        a.bundle / "collision-proxies.json",
        a.fixture / "character.glb",
        artifact_sha256=delivery["artifact_sha256"],
        source=raw["snapshot"],
    )
    ownership = json.loads((a.bundle / "face-ownership.json").read_text("utf-8"))
    if (
        digest(a.bundle / "face-ownership.json")
        != doc["authoring"]["face_ownership_sha256"]
    ):
        raise ValueError("Source face ownership bytes differ")
    if (
        ownership["asset_sha256"] != ASSET_SHA
        or ownership["source_blend_sha256"] != BLEND_SHA
    ):
        raise ValueError("Wrong source ownership variant")
    mesh, rig, mapping = source_mesh(a.fixture, raw)
    before = source_snapshot(mesh, rig)
    owners = ownership["face_bones"]
    source_regions = json.loads((a.fixture / "authoring.json").read_text("utf-8"))[
        "ownership"
    ][mesh.name]
    if (
        len(owners) != len(mesh.data.polygons)
        or ownership["bone_regions"] != BONE_REGIONS
    ):
        raise ValueError("Incomplete native face ownership")
    for bone, region in zip(owners, source_regions):
        if bone == "neck" or BONE_REGIONS.get(bone) != region:
            raise ValueError(
                "Face ownership escaped explicit source region or invented helper skin"
            )
    scale = doc["source"]["normalization"]["scale"]
    rest_points = np.array(
        [
            AXES[:3, :3] @ np.array(mesh.matrix_world @ v.co) / scale
            for v in mesh.data.vertices
        ]
    )
    mesh.data.calc_loop_triangles()
    data = {}
    rest = []
    for proxy in doc["proxies"]:
        name, shape = proxy["bone"], proxy["shape"]
        if proxy["role"] == "non-contact-helper":
            if name != "neck" or any(
                row.get(name, 0) > 0 for row in source_weights(mesh)
            ):
                raise ValueError("Expected the genuinely unweighted source neck helper")
            continue
        hull = ConvexHull(np.array(shape["points"]))
        proof = topology(hull)
        tree = BVHTree.FromPolygons(
            [Vector(v) for v in shape["points"]],
            hull.simplices.tolist(),
            all_triangles=True,
        )
        ids = sorted(
            {
                i
                for face, owner in zip(mesh.data.polygons, owners)
                if owner == name
                for i in face.vertices
            }
        )
        cohort_faces = [
            tuple(t.vertices)
            for t in mesh.data.loop_triangles
            if owners[t.polygon_index] == name
        ]
        if not ids or not cohort_faces:
            raise ValueError("Missing source-owned surface cohort")
        source_tree = BVHTree.FromPolygons(
            [Vector(v) for v in rest_points], cohort_faces, all_triangles=True
        )
        exact = ConvexHull(rest_points[ids])
        exact_tree = BVHTree.FromPolygons(
            [Vector(v) for v in rest_points[ids]],
            exact.simplices.tolist(),
            all_triangles=True,
        )
        offset = offset_matrix(proxy["bone_local_transform"])
        world = raw["world"][raw["indices"][name]] @ offset
        surface_distance, excess = [], []
        for v in shape["points"]:
            point = world @ Vector(v)
            surface_distance.append(source_tree.find_nearest(point)[3] * scale)
            outside = (
                np.max(exact.equations[:, :3] @ np.array(point) + exact.equations[:, 3])
                > 1e-8
            )
            excess.append(exact_tree.find_nearest(point)[3] * scale if outside else 0.0)
        rest.append(
            {
                "bone": name,
                "source_vertices": len(ids),
                "source_triangles": len(cohort_faces),
                "outside_exact_source_hull_distance_m": summary(np.array(excess)),
                "distance_to_open_source_surface_m": summary(
                    np.array(surface_distance)
                ),
                "topology": proof,
            }
        )
        data[name] = {
            "proxy": proxy,
            "ids": ids,
            "hull": hull,
            "tree": tree,
            "offset": offset,
        }
    poses, max_transport = [], 0.0
    rig.data.pose_position = "POSE"
    arrays = raw["arrays"]
    for label, rotations in cases():
        world = global_pose(raw, rotations)
        for name, matrix in zip(raw["names"], world):
            rig.pose.bones[name].matrix = Matrix(
                (np.linalg.inv(AXES) @ np.array(matrix)).tolist()
            )
            bpy.context.view_layer.update()
        native, _ = evaluated_native(mesh)
        palette = np.array(world) @ raw["ib"]
        posed, _ = lbs(
            palette,
            arrays["POSITION"],
            arrays["NORMAL"],
            arrays["JOINTS_0"].astype(int),
            arrays["WEIGHTS_0"],
        )
        transport = float(
            np.max(np.linalg.norm(posed * scale - native[mapping], axis=1))
        )
        max_transport = max(max_transport, transport)
        measures = []
        for name, entry in data.items():
            inv = np.linalg.inv(np.array(world[raw["indices"][name]] @ entry["offset"]))
            points = native[entry["ids"]] / scale
            local = (inv @ np.column_stack((points, np.ones(len(points)))).T).T[:, :3]
            halfspaces = entry["hull"].equations
            outside = (
                np.max(local @ halfspaces[:, :3].T + halfspaces[:, 3], axis=1) > 1e-8
            )
            gaps = np.zeros(len(local))
            for i in np.flatnonzero(outside):
                gaps[i] = entry["tree"].find_nearest(Vector(local[i]))[3] * scale
            measures.append(
                {
                    "bone": name,
                    "outside_owned_vertices": int(
                        np.count_nonzero(gaps > POLICY["max_rest_owned_vertex_gap_m"])
                    ),
                    "owned_skin_gap_m": summary(gaps),
                }
            )
        poses.append(
            {
                "id": label,
                "kind": "native-local-isolated-probe" if rotations else "native-rest",
                "rotations": rotations,
                "source_raw_transport_max_m": transport,
                "fit": measures,
                "complete_surface_union_fit": union_gap(
                    native / scale, data, world, raw, scale
                ),
                "strict_consumer_contact_acceptance": False,
            }
        )
    for bone in rig.pose.bones:
        bone.matrix_basis.identity()
    bpy.context.view_layer.update()
    if before != source_snapshot(mesh, rig):
        raise ValueError("Qualification changed source authority")
    regions = set(BONE_REGIONS.values())
    absence = {}
    for region in sorted(regions - {"body-core"}):
        selected = select_present(doc, raw["snapshot"], regions - {region})
        if len(selected) != 14 or any(proxy["region"] == region for proxy in selected):
            raise ValueError("Absent source region retained phantom physical support")
        absence[region] = {"present_bodies": len(selected), "removed_bodies": 3}
    portable = a.output / "source-free"
    portable.mkdir()
    for name in ("collision-proxies.json", "delivery.json"):
        shutil.copyfile(a.bundle / name, portable / name)
    load_verified(
        portable / "collision-proxies.json",
        a.fixture / "character.glb",
        artifact_sha256=delivery["artifact_sha256"],
        source=raw["snapshot"],
    )
    rest_gap = max(r["owned_skin_gap_m"]["max"] for r in poses[0]["fit"])
    excess = max(r["outside_exact_source_hull_distance_m"]["max"] for r in rest)
    passed = (
        rest_gap <= POLICY["max_rest_owned_vertex_gap_m"]
        and excess <= POLICY["max_rest_hull_excess_m"]
        and max_transport <= POLICY["max_transport_error_m"]
    )
    report = {
        "schema_version": 1,
        "asset_sha256": ASSET_SHA,
        "artifact_sha256": delivery["artifact_sha256"],
        "policy": POLICY,
        "passed": passed,
        "rest_max_owned_skin_gap_m": rest_gap,
        "rest_max_hull_excess_m": excess,
        "source_raw_max_transport_m": max_transport,
        "rest": rest,
        "poses": poses,
        "absent_regions": absence,
        "broken_attached_policy": "retain-owned-proxies",
        "source_authority_unchanged": True,
        "source_free_sidecar_load_passed": True,
        "producer_status": "rest-fit-and-pose-transport-qualified-bent-fit-review-required",
        "bent_complete_union_max_skin_gap_m": max(
            p["complete_surface_union_fit"]["skin_gap_m"]["max"] for p in poses[1:]
        ),
        "bent_complete_union_5mm_coverage_passed": all(
            p["complete_surface_union_fit"]["skin_gap_m"]["max"] <= 0.005
            for p in poses[1:]
        ),
        "consumer_admission": False,
        "physics_acceptance": False,
        "limits": "Bent-skin fit is observed, not declared skin/terrain contact or Jolt/inertia/passive-limb acceptance",
    }
    dump(a.output / "qualification.json", report)
    if not passed:
        raise ValueError(
            f"Collision source fit rejected: rest gap={rest_gap}, excess={excess}, transport={max_transport}"
        )
    print(
        "Collision producer gates PASS",
        len(poses),
        "poses; rest gap",
        rest_gap,
        "excess",
        excess,
        flush=True,
    )


if __name__ == "__main__":
    main()
