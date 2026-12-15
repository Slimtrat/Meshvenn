"""Find and independently verify separation witnesses on the frozen source."""

import argparse
import json
from pathlib import Path
import sys

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.collision_source import (
    ROOT,
    ASSET_SHA,
    POLICY,
    read_fixture,
    source_mesh,
    AXES,
    dump,
)
from scripts.qualify_collision_proxies import cases, global_pose
from scripts.cloth_replay_math import lbs
from meshvenn_collision import canonical_bytes, digest, load_verified
from meshvenn_collision.feasibility import union_separation_bound
from meshvenn_collision.geometry import vector, number


def flatten(matrix):
    return matrix[:3, :].T.reshape(-1).tolist()


def reference_cohorts(raw, mesh, ownership):
    from scipy.spatial import ConvexHull

    scale = raw["snapshot"].identity["normalization"]["scale"]
    points = np.array(
        [
            AXES[:3, :3] @ np.array(mesh.matrix_world @ v.co) / scale
            for v in mesh.data.vertices
        ]
    )
    result = {}
    for bone in sorted(set(ownership["face_bones"])):
        ids = sorted(
            {
                i
                for face, owner in zip(mesh.data.polygons, ownership["face_bones"])
                if owner == bone
                for i in face.vertices
            }
        )
        vertices = points[ids]
        hull = ConvexHull(vertices)
        result[bone] = {
            "points": vertices,
            "hull": hull,
            "tree": BVHTree.FromPolygons(
                [Vector(v) for v in vertices],
                hull.simplices.tolist(),
                all_triangles=True,
            ),
        }
    if len(result) != 16:
        raise ValueError("All sixteen declared surface bodies must participate")
    return result


def witness_for(raw, cohorts, label, rotations, mapping, points=None):
    scale = raw["snapshot"].identity["normalization"]["scale"]
    radius = POLICY["max_rest_hull_excess_m"] / scale
    world = global_pose(raw, rotations)
    if points is None:
        arrays = raw["arrays"]
        points, _ = lbs(
            np.array(world) @ raw["ib"],
            arrays["POSITION"],
            arrays["NORMAL"],
            arrays["JOINTS_0"].astype(int),
            arrays["WEIGHTS_0"],
        )
    minimum = np.full(len(points), np.inf)
    for bone, cohort in cohorts.items():
        i = raw["indices"][bone]
        inverse_delta = np.array(raw["world"][i]) @ np.linalg.inv(np.array(world[i]))
        rest = (inverse_delta @ np.column_stack((points, np.ones(len(points)))).T).T[
            :, :3
        ]
        eq = cohort["hull"].equations
        denominators = np.linalg.norm(eq[:, :3] @ inverse_delta[:3, :3], axis=1)
        bound = (
            np.maximum(
                0,
                np.max((rest @ eq[:, :3].T + eq[:, 3] - radius) / denominators, axis=1),
            )
            * scale
        )
        minimum = np.minimum(minimum, bound)
    index = int(np.argmax(minimum))
    point = points[index]
    normals, frames = {}, {}
    for bone, cohort in cohorts.items():
        i = raw["indices"][bone]
        inverse_delta = np.array(raw["world"][i]) @ np.linalg.inv(np.array(world[i]))
        q = (inverse_delta @ np.append(point, 1))[:3]
        hit = cohort["tree"].find_nearest(Vector(q))[0]
        n = q - np.array(hit)
        if np.linalg.norm(n) <= 1e-9:
            n = cohort["hull"].equations[0, :3]
        normals[bone] = (n / np.linalg.norm(n)).tolist()
        frames[bone] = flatten(inverse_delta)
    certificate = union_separation_bound(
        point.tolist(),
        normals,
        {name: c["points"].tolist() for name, c in cohorts.items()},
        frames,
        max_rest_excess_m=POLICY["max_rest_hull_excess_m"],
        normalization_scale=scale,
        target_gap_m=0.005,
    )
    return {
        "pose": label,
        "rotations": rotations,
        "glb_vertex_index": index,
        "source_vertex_index": int(mapping[index]),
        "native_point": point.tolist(),
        "supporting_normals_rest": normals,
        "rest_from_pose": frames,
        "certificate": certificate,
    }


def verify_record(raw, cohorts, record, mapping, expected_cases):
    label = record["pose"]
    if label not in expected_cases or canonical_bytes(
        record["rotations"]
    ) != canonical_bytes(expected_cases[label]):
        raise ValueError("Witness changed a frozen probe")
    i = record["glb_vertex_index"]
    arrays = raw["arrays"]
    if (
        type(i) is not int
        or not 0 <= i < len(arrays["POSITION"])
        or type(record["source_vertex_index"]) is not int
        or record["source_vertex_index"] != int(mapping[i])
    ):
        raise ValueError("Witness source vertex does not exist")
    world = global_pose(raw, record["rotations"])
    points, _ = lbs(
        np.array(world) @ raw["ib"],
        arrays["POSITION"][i : i + 1],
        arrays["NORMAL"][i : i + 1],
        arrays["JOINTS_0"][i : i + 1].astype(int),
        arrays["WEIGHTS_0"][i : i + 1],
    )
    point = points[0]
    if np.max(abs(point - np.array(vector(record["native_point"])))) > 2e-5:
        raise ValueError("Witness point differs from actual GLB skinning")
    frames = {
        name: flatten(
            np.array(raw["world"][raw["indices"][name]])
            @ np.linalg.inv(np.array(world[raw["indices"][name]]))
        )
        for name in cohorts
    }
    if set(record["rest_from_pose"]) != set(frames) or any(
        np.max(abs(np.array(frames[n]) - vector(record["rest_from_pose"][n], 12)))
        > 2e-5
        for n in frames
    ):
        raise ValueError("Witness substituted a source frame or omitted a body")
    # Recompute from actual source and frames. Stored distances are not trusted.
    result = union_separation_bound(
        point.tolist(),
        record["supporting_normals_rest"],
        {name: c["points"].tolist() for name, c in cohorts.items()},
        frames,
        max_rest_excess_m=POLICY["max_rest_hull_excess_m"],
        normalization_scale=raw["snapshot"].identity["normalization"]["scale"],
        target_gap_m=0.005,
    )
    claimed = record["certificate"]
    if (
        claimed["target_gap_m"] != 0.005
        or type(claimed["infeasible_for_frozen_envelopes"]) is not bool
        or abs(
            result["union_gap_lower_bound_m"]
            - number(claimed["union_gap_lower_bound_m"])
        )
        > 1e-5
        or result["infeasible_for_frozen_envelopes"]
        != claimed["infeasible_for_frozen_envelopes"]
        or set(claimed["body_gap_lower_bounds_m"]) != set(cohorts)
        or any(
            abs(
                number(claimed["body_gap_lower_bounds_m"][n])
                - result["body_gap_lower_bounds_m"][n]
            )
            > 1e-5
            for n in cohorts
        )
    ):
        raise ValueError("Witness overclaims its replayed geometric bound")
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--fixture",
        type=Path,
        default=ROOT / "example/v2/modular/StytchDollDistalChains",
    )
    p.add_argument(
        "--bundle",
        type=Path,
        default=ROOT / "example/v2/collision/StytchDollDistalChains",
    )
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--geometry-deps", type=Path, required=True)
    p.add_argument("--verify", type=Path)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    sys.path.insert(0, str(a.geometry_deps.resolve(strict=True)))
    a.output.mkdir(parents=True, exist_ok=False)
    raw = read_fixture(a.fixture)
    receipt = json.loads((a.bundle / "delivery.json").read_text("utf-8"))
    doc = load_verified(
        a.bundle / "collision-proxies.json",
        a.fixture / "character.glb",
        artifact_sha256=receipt["artifact_sha256"],
        source=raw["snapshot"],
    )
    ownership = json.loads((a.bundle / "face-ownership.json").read_text("utf-8"))
    if (
        digest(a.bundle / "face-ownership.json")
        != doc["authoring"]["face_ownership_sha256"]
    ):
        raise ValueError("Frozen face cohorts changed")
    mesh, rig, mapping = source_mesh(a.fixture, raw)
    cohorts = reference_cohorts(raw, mesh, ownership)
    scale = doc["source"]["normalization"]["scale"]
    if a.verify:
        report = json.loads(a.verify.read_text("utf-8"))
        if (
            report["source_asset_sha256"] != ASSET_SHA
            or report["reference_artifact_sha256"] != receipt["artifact_sha256"]
            or report["face_ownership_sha256"]
            != doc["authoring"]["face_ownership_sha256"]
            or report["max_rest_excess_m"] != POLICY["max_rest_hull_excess_m"]
            or report["target_gap_m"] != 0.005
        ):
            raise ValueError("Witness source or budget identity changed")
        expected = dict(cases())
        if {r["pose"] for r in report["poses"]} != set(expected) or len(
            report["poses"]
        ) != len(expected):
            raise ValueError("Witness probe coverage changed")
        results = [
            verify_record(raw, cohorts, r, mapping, expected) for r in report["poses"]
        ]
        dump(
            a.output / "verified.json",
            {
                "passed": True,
                "scope": "Source-bound separation proof only",
                "infeasible_pose_count": sum(
                    r["infeasible_for_frozen_envelopes"] for r in results
                ),
                "worst_certified_lower_bound_m": max(
                    r["union_gap_lower_bound_m"] for r in results
                ),
            },
        )
        print("Separation witnesses verified against actual source", flush=True)
        return
    records = []
    for label, rotations in cases():
        records.append(witness_for(raw, cohorts, label, rotations, mapping))
    report = {
        "schema_version": 1,
        "source_asset_sha256": ASSET_SHA,
        "reference_artifact_sha256": receipt["artifact_sha256"],
        "face_ownership_sha256": doc["authoring"]["face_ownership_sha256"],
        "max_rest_excess_m": POLICY["max_rest_hull_excess_m"],
        "target_gap_m": 0.005,
        "poses": records,
        "infeasible_pose_count": sum(
            r["certificate"]["infeasible_for_frozen_envelopes"] for r in records
        ),
        "worst_certified_lower_bound_m": max(
            r["certificate"]["union_gap_lower_bound_m"] for r in records
        ),
        "scope": "All sixteen surfaces, optimistic complete-body union, fixed source cohorts and rest budget; not all possible anatomies or physics admission",
    }
    dump(a.output / "feasibility.json", report)
    print(
        "Feasibility audit",
        report["infeasible_pose_count"],
        "infeasible poses; lower bound",
        report["worst_certified_lower_bound_m"],
        flush=True,
    )


if __name__ == "__main__":
    main()
