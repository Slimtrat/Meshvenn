"""Pose-informed convex envelopes within the original frozen rest cohorts/budgets."""

import argparse
from copy import deepcopy
import itertools
import json
import math
from pathlib import Path
import shutil
import sys

import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.collision_source import (
    POLICY,
    read_fixture,
    source_mesh,
    dump,
    offset_matrix,
)
from scripts.audit_collision_feasibility import reference_cohorts
from scripts.qualify_collision_proxies import cases, global_pose
from scripts.cloth_replay_math import lbs
from scripts.author_stytch_doll import source_snapshot
from meshvenn_collision import digest, load_verified, write_new
from scripts.collision_probe_sets import (
    TRAINING_SET_ID,
    continuous_training_cases,
    fingerprint,
)
from scripts.collision_serialization import canonical_surface


def transform_points(matrix, points):
    return (matrix @ np.column_stack((points, np.ones(len(points)))).T).T[:, :3]


def clipped_hull(constraints, reference, bone_rest, scale):
    """Outer supporting planes, clipped against the frozen source +40mm envelope."""
    from scipy.spatial import HalfspaceIntersection

    center = constraints.mean(axis=0)
    points = constraints - center
    planes = []
    for xyz in itertools.product(range(-2, 3), repeat=3):
        if math.gcd(*xyz) != 1:
            continue
        n = np.array(xyz, dtype=float)
        n /= np.linalg.norm(n)
        planes.append((*n, -float(np.max(points @ n)) - 1e-5))
    for iteration in range(128):
        intersection = HalfspaceIntersection(np.array(planes), np.zeros(3))
        vertices = intersection.intersections
        # Retire inactive constraints, not geometric detail. Only active
        # support planes consume the frozen 130-plane /256-vertex budget.
        planes = [planes[i] for i in sorted(intersection.dual_vertices.tolist())]
        world = transform_points(bone_rest, vertices + center)
        eq = reference["hull"].equations
        outside = np.max(world @ eq[:, :3].T + eq[:, 3], axis=1) > 1e-8
        distances = np.zeros(len(world))
        nearest = {}
        for i in np.flatnonzero(outside):
            hit, _, _, distance = reference["tree"].find_nearest(Vector(world[i]))
            distances[i] = distance * scale
            nearest[int(i)] = np.array(hit)
        worst = int(np.argmax(distances))
        if distances[worst] <= POLICY["max_rest_hull_excess_m"] - 1e-5:
            break
        if len(planes) >= POLICY["max_support_planes"]:
            raise ValueError(
                f"Rest-excess clipping exceeded its plane budget: {distances[worst]}m"
            )
        normal = world[worst] - nearest[worst]
        normal /= np.linalg.norm(normal)
        support = float(np.max(reference["points"] @ normal))
        local_normal = normal @ bone_rest[:3, :3]
        origin = bone_rest[:3, :3] @ center + bone_rest[:3, 3]
        limit = (
            support
            + (POLICY["max_rest_hull_excess_m"] - 0.0005) / scale
            - float(normal @ origin)
        )
        # A previous profile can already approach the 40mm limit. Preserve
        # every parent constraint with 1um clearance, without raising that limit.
        limit = max(limit, float(np.max(points @ local_normal)) + 1e-6 / scale)
        maximum_limit = (
            support
            + (POLICY["max_rest_hull_excess_m"] - 1e-5) / scale
            - float(normal @ origin)
        )
        if limit > maximum_limit:
            raise ValueError("Parent constraint leaves no conservative clipping margin")
        if np.max(points @ local_normal) - limit > 1e-7:
            raise ValueError("Clipping would discard a source/feedback constraint")
        planes.append((*local_normal, -limit))
    else:
        raise ValueError("Clipping iteration budget exhausted")
    unique = {}
    for vertex in vertices:
        unique.setdefault(tuple(np.round(vertex, 9)), vertex)
    return (
        center,
        {
            "kind": "convex",
            "points": [
                v.tolist() for v in sorted(unique.values(), key=lambda v: tuple(v))
            ],
        },
        len(planes),
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--fixture",
        type=Path,
        default=ROOT / "example/v2/modular/StytchDollDistalChains",
    )
    p.add_argument(
        "--reference",
        type=Path,
        default=ROOT / "example/v2/collision/StytchDollDistalChains",
    )
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--geometry-deps", type=Path, required=True)
    p.add_argument(
        "--probe-set", choices=("original22", "continuous222"), default="original22"
    )
    p.add_argument(
        "--feedback-radius-m", type=float, choices=(0.037, 0.032, 0.025), default=0.037
    )
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    sys.path.insert(0, str(a.geometry_deps.resolve(strict=True)))
    from scipy.spatial import ConvexHull

    a.output.mkdir(parents=True, exist_ok=False)
    probes = list(
        continuous_training_cases() if a.probe_set == "continuous222" else cases()
    )
    if a.probe_set == "continuous222":
        dump(
            a.output / "training-probes.json",
            {
                "id": TRAINING_SET_ID,
                "sha256": fingerprint(probes),
                "cases": [
                    {"id": label, "rotations": rotations} for label, rotations in probes
                ],
            },
        )
    dump(
        a.output / "budget.json",
        dict(
            POLICY,
            feedback_radius_m=a.feedback_radius_m,
            frozen_reference_receipt_sha256=digest(a.reference / "delivery.json"),
        ),
    )
    raw = read_fixture(a.fixture)
    receipt = json.loads((a.reference / "delivery.json").read_text("utf-8"))
    doc = load_verified(
        a.reference / "collision-proxies.json",
        a.fixture / "character.glb",
        artifact_sha256=receipt["artifact_sha256"],
        source=raw["snapshot"],
    )
    if (
        digest(a.reference / "face-ownership.json")
        != doc["authoring"]["face_ownership_sha256"]
    ):
        raise ValueError("Frozen rest reference cohorts changed")
    mesh, rig, _ = source_mesh(a.fixture, raw)
    before = source_snapshot(mesh, rig)
    ownership = json.loads((a.reference / "face-ownership.json").read_text("utf-8"))
    cohorts = reference_cohorts(raw, mesh, ownership)
    scale = doc["source"]["normalization"]["scale"]
    by_name = {v["bone"]: v for v in doc["proxies"]}
    constraints = {}
    base_hulls = {}
    for name in cohorts:
        proxy = by_name[name]
        points = transform_points(
            np.array(offset_matrix(proxy["bone_local_transform"])),
            np.array(proxy["shape"]["points"]),
        )
        constraints[name] = [points]
        base_hulls[name] = ConvexHull(points)
    region_ids = {
        region: np.unique(raw["triangles"][np.array(raw["regions"]) == region])
        for region in set(raw["regions"])
    }
    regions = {
        region: sorted(n for n in cohorts if raw["snapshot"].bone_regions[n] == region)
        for region in region_ids
    }
    arrays = raw["arrays"]
    feedback_counts = {n: 0 for n in cohorts}
    for label, rotations in probes:
        if not rotations:
            continue
        world = global_pose(raw, rotations)
        posed, _ = lbs(
            np.array(world) @ raw["ib"],
            arrays["POSITION"],
            arrays["NORMAL"],
            arrays["JOINTS_0"].astype(int),
            arrays["WEIGHTS_0"],
        )
        for region, indices in region_ids.items():
            points = posed[indices]
            covered = np.zeros(len(points), dtype=bool)
            rest_by_bone = {}
            for name in regions[region]:
                i = raw["indices"][name]
                bone_local = transform_points(np.linalg.inv(np.array(world[i])), points)
                eq = base_hulls[name].equations
                covered |= (
                    np.max(bone_local @ eq[:, :3].T + eq[:, 3], axis=1) * scale <= 0.005
                )
                delta_inverse = np.array(raw["world"][i]) @ np.linalg.inv(
                    np.array(world[i])
                )
                rest_by_bone[name] = transform_points(delta_inverse, points)
            for j in np.flatnonzero(~covered):
                choices = []
                for name in regions[region]:
                    q = rest_by_bone[name][j]
                    ref = cohorts[name]
                    if (
                        np.max(
                            ref["hull"].equations[:, :3] @ q
                            + ref["hull"].equations[:, 3]
                        )
                        <= 1e-8
                    ):
                        hit, distance = q, 0.0
                    else:
                        hit, _, _, distance = ref["tree"].find_nearest(Vector(q))
                        hit = np.array(hit)
                    choices.append((distance, name, q, hit))
                distance, name, q, hit = min(
                    choices, key=lambda item: (item[0], item[1])
                )
                target = (
                    q
                    if distance * scale <= a.feedback_radius_m
                    else hit + (q - hit) * (a.feedback_radius_m / (scale * distance))
                )
                i = raw["indices"][name]
                local = transform_points(
                    np.linalg.inv(np.array(raw["world"][i])), target[None, :]
                )
                constraints[name].append(local)
                feedback_counts[name] += 1
    candidate = deepcopy(doc)
    candidate["profile_id"] = (
        f"stytch-doll-distal-pose-envelope-{round(a.feedback_radius_m*1000):02d}"
    )
    candidate["profile_version"] = 1
    if a.probe_set == "continuous222":
        candidate["profile_id"] += "-continuous222"
        candidate["profile_version"] = 2
    candidate["authoring"][
        "recipe"
    ] = "frozen-cohort-region-pose-feedback-rest-clipped-v1"
    if a.probe_set == "continuous222":
        candidate["authoring"][
            "recipe"
        ] = "frozen-cohort-continuous222-feedback-rest-clipped-q6-v2"
    results = []
    for proxy in candidate["proxies"]:
        name = proxy["bone"]
        if name not in cohorts:
            continue
        i = raw["indices"][name]
        try:
            center, shape, planes = clipped_hull(
                np.concatenate(constraints[name]),
                cohorts[name],
                np.array(raw["world"][i]),
                scale,
            )
        except ValueError as exc:
            dump(
                a.output / "rejection.json",
                {
                    "bone": name,
                    "reason": str(exc),
                    "feedback_radius_m": a.feedback_radius_m,
                    "policy": POLICY,
                    "feedback_counts": feedback_counts,
                    "source_unchanged": before == source_snapshot(mesh, rig),
                },
            )
            raise
        offset = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, *center.tolist()]
        if a.probe_set == "continuous222":
            offset, shape["points"] = canonical_surface(offset, shape["points"])
        proxy["bone_local_transform"], proxy["shape"] = offset, shape
        old_volume = float(base_hulls[name].volume)
        new_volume = float(ConvexHull(np.array(shape["points"])).volume)
        results.append(
            {
                "bone": name,
                "feedback_points": feedback_counts[name],
                "support_planes": planes,
                "convex_points": len(shape["points"]),
                "volume_ratio_to_reference": new_volume / old_volume,
            }
        )
    shutil.copyfile(
        a.reference / "face-ownership.json", a.output / "face-ownership.json"
    )
    sha = write_new(
        a.output / "collision-proxies.json", candidate, source=raw["snapshot"]
    )
    if before != source_snapshot(mesh, rig):
        raise ValueError("Pose fitting changed source authority")
    dump(
        a.output / "pose-authoring.json",
        {
            "reference_artifact_sha256": receipt["artifact_sha256"],
            "feedback_radius_m": a.feedback_radius_m,
            "policy": POLICY,
            "bones": results,
            "training_probe_set": a.probe_set,
            "training_probe_count": len(probes),
            "training_probe_sha256": fingerprint(probes),
            "cohorts_unchanged": True,
            "scope": "Only public native training probes; no held-out pose feedback, source/weights/rig/threshold edits or consumer admission",
        },
    )
    dump(
        a.output / "delivery.json",
        dict(
            receipt,
            artifact_sha256=sha,
            reference_artifact_sha256=receipt["artifact_sha256"],
            authoring_sha256=digest(a.output / "face-ownership.json"),
            producer_status="unqualified-new-pose-fit-candidate",
        ),
    )
    print(
        "Pose-fit candidate",
        sha,
        "max points",
        max(r["convex_points"] for r in results),
        flush=True,
    )


if __name__ == "__main__":
    main()
