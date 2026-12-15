"""Independent same-input comparison, including probes never used for fitting."""

import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.collision_source import (
    POLICY,
    AXES,
    read_fixture,
    source_mesh,
    dump,
    offset_matrix,
)
from scripts.qualify_collision_proxies import cases, global_pose, union_gap
from scripts.audit_collision_feasibility import (
    reference_cohorts,
    witness_for,
    verify_record,
)
from scripts.audit_cloth_replay import evaluated_native
from scripts.cloth_replay_math import lbs
from scripts.author_stytch_doll import source_snapshot
from meshvenn_collision import digest, load_verified
from scripts.collision_probe_sets import (
    TRAINING_SET_ID,
    FRESH_SET_ID,
    continuous_training_cases,
    fresh_evaluation_cases,
    fingerprint,
    signature,
)


def held_out_cases():
    for stem, axis in (
        ("upper_arm", "Z"),
        ("forearm", "Z"),
        ("thigh", "X"),
        ("shin", "X"),
        ("foot", "X"),
    ):
        angles = (15, 45) if stem == "foot" else (15, 30, 60, 75)
        for side in ("L", "R"):
            for angle in angles:
                yield f"held-{stem}.{side}-{angle}", {f"{stem}.{side}": (axis, angle)}
    yield "held-both-arms", {
        "upper_arm.L": ("Z", 30),
        "forearm.L": ("Z", 60),
        "upper_arm.R": ("Z", 60),
        "forearm.R": ("Z", 30),
    }
    yield "held-both-legs", {
        "thigh.L": ("X", 30),
        "shin.L": ("X", 60),
        "foot.L": ("X", 45),
        "thigh.R": ("X", 60),
        "shin.R": ("X", 30),
        "foot.R": ("X", 15),
    }
    yield "held-mixed", {
        "upper_arm.R": ("Z", 75),
        "forearm.R": ("Z", 60),
        "thigh.L": ("X", 30),
        "shin.L": ("X", 75),
        "foot.L": ("X", 45),
    }


def data_for(document):
    from scipy.spatial import ConvexHull

    result = {}
    for proxy in document["proxies"]:
        if proxy["role"] != "surface":
            continue
        points = np.array(proxy["shape"]["points"])
        hull = ConvexHull(points)
        result[proxy["bone"]] = {
            "proxy": proxy,
            "points": points,
            "offset": offset_matrix(proxy["bone_local_transform"]),
            "hull": hull,
            "tree": BVHTree.FromPolygons(
                [Vector(v) for v in points], hull.simplices.tolist(), all_triangles=True
            ),
        }
    return result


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
    p.add_argument("--candidate", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--geometry-deps", type=Path, required=True)
    p.add_argument(
        "--probe-set", choices=("original61", "continuous-v1"), default="original61"
    )
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    sys.path.insert(0, str(a.geometry_deps.resolve(strict=True)))
    a.output.mkdir(parents=True, exist_ok=False)
    raw = read_fixture(a.fixture)
    documents = []
    receipts = []
    for folder in (a.reference, a.candidate):
        receipt = json.loads((folder / "delivery.json").read_text("utf-8"))
        documents.append(
            load_verified(
                folder / "collision-proxies.json",
                a.fixture / "character.glb",
                artifact_sha256=receipt["artifact_sha256"],
                source=raw["snapshot"],
            )
        )
        receipts.append(receipt)
    if (a.reference / "face-ownership.json").read_bytes() != (
        a.candidate / "face-ownership.json"
    ).read_bytes():
        raise ValueError("Pose fitting changed the frozen anatomical cohorts")
    if documents[0]["source"] != documents[1]["source"]:
        raise ValueError("Different GLB/rest/normalization identities")
    if [v for v in documents[0]["proxies"] if v["role"] != "surface"] != [
        v for v in documents[1]["proxies"] if v["role"] != "surface"
    ]:
        raise ValueError("Pose fitting changed a non-contact helper")
    reference, candidate = [data_for(doc) for doc in documents]
    scale = documents[0]["source"]["normalization"]["scale"]
    containment = []
    for name in reference:
        old, new = reference[name], candidate[name]
        points = old["points"]
        old_to_new = np.linalg.inv(np.array(new["offset"])) @ np.array(old["offset"])
        local = (old_to_new @ np.column_stack((points, np.ones(len(points)))).T).T[
            :, :3
        ]
        eq = new["hull"].equations
        violation = float(np.max(local @ eq[:, :3].T + eq[:, 3])) * scale
        if violation > 2e-6:
            raise ValueError(
                "A new body no longer contains its reference shape: " + name
            )
        containment.append(
            {
                "bone": name,
                "reference_containment_plane_violation_m": max(0.0, violation),
                "volume_ratio": float(new["hull"].volume / old["hull"].volume),
            }
        )
    mesh, rig, mapping = source_mesh(a.fixture, raw)
    before = source_snapshot(mesh, rig)
    owners = json.loads((a.reference / "face-ownership.json").read_text("utf-8"))
    cohorts = reference_cohorts(raw, mesh, owners)
    policy = None
    if a.probe_set == "continuous-v1":
        training = list(continuous_training_cases())
        fresh = list(fresh_evaluation_cases())
        if set(signature(r) for _, r in training) & set(signature(r) for _, r in fresh):
            raise ValueError("Evaluation probes overlap fitting inputs")
        frozen = json.loads((a.candidate / "training-probes.json").read_text("utf-8"))
        if (
            frozen["id"] != TRAINING_SET_ID
            or frozen["sha256"] != fingerprint(training)
            or fingerprint((row["id"], row["rotations"]) for row in frozen["cases"])
            != fingerprint(training)
        ):
            raise ValueError("Candidate did not use the frozen training set")
        probes = [(label, r, "training") for label, r in training]
        probes += [(label, r, "exposed-development") for label, r in held_out_cases()]
        probes += [(label, r, "fresh-held-out") for label, r in fresh]
        policy = {
            "id": a.probe_set,
            "training_id": TRAINING_SET_ID,
            "fresh_evaluation_id": FRESH_SET_ID,
            "training_sha256": fingerprint(training),
            "fresh_evaluation_sha256": fingerprint(fresh),
            "training_count": len(training),
            "fresh_evaluation_count": len(fresh),
            "previous_61_status": "exposed-development-not-held-out",
            "development_may_overlap_training": True,
            "improvement_gate": "No per-probe regression above 2um; at least one fresh-probe maximum gap reduced by more than 2um",
        }
    else:
        probes = [(label, r, "training") for label, r in cases()]
        probes += [(label, r, "held-out") for label, r in held_out_cases()]
    expected_cases = {label: r for label, r, _ in probes}
    rows = []
    rig.data.pose_position = "POSE"
    arrays = raw["arrays"]
    for label, rotations, split in probes:
        world = global_pose(raw, rotations)
        for name, matrix in zip(raw["names"], world):
            rig.pose.bones[name].matrix = Matrix(
                (np.linalg.inv(AXES) @ np.array(matrix)).tolist()
            )
            bpy.context.view_layer.update()
        native, _ = evaluated_native(mesh)
        points, _ = lbs(
            np.array(world) @ raw["ib"],
            arrays["POSITION"],
            arrays["NORMAL"],
            arrays["JOINTS_0"].astype(int),
            arrays["WEIGHTS_0"],
        )
        transport = float(
            np.max(np.linalg.norm(points * scale - native[mapping], axis=1))
        )
        if transport > POLICY["max_transport_error_m"]:
            raise ValueError("Held-out source/raw transport failed")
        old_fit = union_gap(native / scale, reference, world, raw, scale)
        new_fit = union_gap(native / scale, candidate, world, raw, scale)
        if new_fit["skin_gap_m"]["max"] > old_fit["skin_gap_m"]["max"] + 2e-6:
            raise ValueError("Pose fit regressed coverage on " + label)
        witness = witness_for(raw, cohorts, label, rotations, mapping, points)
        verified = verify_record(raw, cohorts, witness, mapping, expected_cases)
        rows.append(
            {
                "pose": label,
                "split": split,
                "source_raw_transport_max_m": transport,
                "reference": old_fit,
                "candidate": new_fit,
                "five_mm_vertex_coverage_passed": new_fit["skin_gap_m"]["max"] <= 0.005,
                "separation_witness": witness,
                "verified_gap_lower_bound_m": verified["union_gap_lower_bound_m"],
            }
        )
        if len(rows) % 25 == 0:
            print("Compared", len(rows), "/", len(probes), "probes", flush=True)
    for bone in rig.pose.bones:
        bone.matrix_basis.identity()
    bpy.context.view_layer.update()
    if before != source_snapshot(mesh, rig):
        raise ValueError("Dense replay changed original source authority")
    if policy is not None:
        if not any(
            r["reference"]["skin_gap_m"]["max"] - r["candidate"]["skin_gap_m"]["max"]
            > 2e-6
            for r in rows
            if r["split"] == "fresh-held-out"
        ):
            raise ValueError("No measurable improvement on any fresh evaluation probe")
    elif (
        max(r["candidate"]["skin_gap_m"]["max"] for r in rows)
        >= max(r["reference"]["skin_gap_m"]["max"] for r in rows) - 2e-6
    ):
        raise ValueError("No measurable improvement over the original profile")
    conflicts = [r["pose"] for r in rows if r["verified_gap_lower_bound_m"] > 0.005]
    report = {
        "schema_version": 1,
        "reference_artifact_sha256": receipts[0]["artifact_sha256"],
        "candidate_artifact_sha256": receipts[1]["artifact_sha256"],
        "source": documents[0]["source"],
        "face_ownership_sha256": documents[0]["authoring"]["face_ownership_sha256"],
        "shape_containment": containment,
        "poses": rows,
        "source_unchanged": True,
        "reference_max_vertex_gap_m": max(
            r["reference"]["skin_gap_m"]["max"] for r in rows
        ),
        "candidate_max_vertex_gap_m": max(
            r["candidate"]["skin_gap_m"]["max"] for r in rows
        ),
        "five_mm_vertex_coverage_passed": all(
            r["five_mm_vertex_coverage_passed"] for r in rows
        ),
        "no_regressions_passed": True,
        "pose_transport_passed": True,
        "regeneration_decision": {
            "all_probe_5mm_objective": (
                "stop-constraint-conflict" if conflicts else "not-certified-infeasible"
            ),
            "witness_poses": conflicts,
            "scope": "A zero lower bound never certifies positive coverage",
        },
        "consumer_admission": False,
        "physics_acceptance": False,
        "scope": "Sampled source-vertex coverage on public native probes, including held-out probes. No continuous surface/terrain or solver certificate.",
    }
    if policy is not None:
        report["probe_policy"] = policy
        report["scope"] = (
            "Sampled source-vertex coverage on frozen training, exposed development and fresh evaluation probes. No continuous surface/terrain or solver certificate."
        )
        report["splits"] = {
            split: {
                "count": sum(r["split"] == split for r in rows),
                "reference_5mm_count": sum(
                    r["reference"]["skin_gap_m"]["max"] <= 0.005
                    for r in rows
                    if r["split"] == split
                ),
                "candidate_5mm_count": sum(
                    r["five_mm_vertex_coverage_passed"]
                    for r in rows
                    if r["split"] == split
                ),
                "reference_max_vertex_gap_m": max(
                    r["reference"]["skin_gap_m"]["max"]
                    for r in rows
                    if r["split"] == split
                ),
                "candidate_max_vertex_gap_m": max(
                    r["candidate"]["skin_gap_m"]["max"]
                    for r in rows
                    if r["split"] == split
                ),
                "improved_by_more_than_2um": sum(
                    r["reference"]["skin_gap_m"]["max"]
                    - r["candidate"]["skin_gap_m"]["max"]
                    > 2e-6
                    for r in rows
                    if r["split"] == split
                ),
            }
            for split in ("training", "exposed-development", "fresh-held-out")
        }
    dump(a.output / "dense-comparison.json", report)
    print(
        "Dense comparison",
        len(rows),
        "poses; gap",
        report["reference_max_vertex_gap_m"],
        "->",
        report["candidate_max_vertex_gap_m"],
        flush=True,
    )


if __name__ == "__main__":
    main()
