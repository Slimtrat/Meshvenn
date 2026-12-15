"""Exact final-modifier Walk replay on an explicitly authored source variant.

Reference poses are diagnostic transforms only when the asset identity differs;
the native rest hierarchy must match exactly. Actual consumer admission remains
separate. No getters-after-IK-restoration or posed-normal recomputation is used.
"""

import argparse, json, sys
from pathlib import Path
import bpy, numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT / "packages/meshvenn_humanoid/src"))
from meshvenn_humanoid.blender import source
from scripts.author_stytch_cloth import api
from scripts.audit_cloth_replay import (
    rest_correspondence,
    apply_world_pose,
    evaluated_native,
)
from scripts.cloth_replay_math import (
    AXES,
    MATRIX_LAYOUT,
    POSE_CONVENTION,
    matrix,
    accumulated,
    lbs,
    coherence,
    summary,
)
from scripts.cloth_lod import write_json


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fixture", type=Path, required=True)
    p.add_argument("--capture", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args(argv if argv is not None else sys.argv[sys.argv.index("--") + 1 :])
    fixture, capture, out = (
        a.fixture.resolve(strict=True),
        a.capture.resolve(strict=True),
        a.output.resolve(),
    )
    out.mkdir(parents=True, exist_ok=False)
    manifest = json.loads((fixture / "manifest.json").read_text("utf-8"))
    if (
        source.digest(fixture / "character.glb") != manifest["sha256"]
        or source.digest(fixture / "source.blend") != manifest["editable_source_sha256"]
    ):
        raise ValueError("Frozen candidate hash mismatch")
    policy = dict(
        native_raw_max_error_in_heights=2e-5,
        rest_matrix_tolerance=2e-6,
        applied_matrix_tolerance=2e-4,
        scope="Exact export transport on final-modifier source-reference transforms; no visual acceptance or new consumer capture claim",
    )
    write_json(out / "budget.json", policy)
    reader = api("implementations.glb_export.modular_gltf")
    g, bin = reader.read_glb(fixture / "character.glb")
    if len(g["skins"]) != 1:
        raise ValueError("Expected one common native skin")
    skin = g["skins"][0]
    names = [g["nodes"][i]["name"] for i in skin["joints"]]
    ib = (
        np.array(reader.read_accessor(g, bin, skin["inverseBindMatrices"]))
        .reshape(-1, 4, 4)
        .transpose(0, 2, 1)
    )
    attrs = {}
    triangles = []
    arm_mask = []
    offset = 0
    spec = api("core.modular_character").ModularCharacterSpec.from_dict(
        json.loads((fixture / "authoring.json").read_text("utf-8"))
    )
    arm_nodes = {
        r.node_name for r in spec.regions if r.role in ("left-arm", "right-arm")
    }
    for node in g["nodes"]:
        if "mesh" not in node:
            continue
        for primitive in g["meshes"][node["mesh"]]["primitives"]:
            decoded = {
                k: np.array(reader.read_accessor(g, bin, v))
                for k, v in primitive["attributes"].items()
            }
            for key, rows in decoded.items():
                attrs.setdefault(key, []).extend(rows)
            tri = np.array(reader.read_accessor(g, bin, primitive["indices"])).reshape(
                -1, 3
            )
            triangles.extend(tri + offset)
            arm_mask.extend([node["name"] in arm_nodes] * len(tri))
            offset += len(decoded["POSITION"])
    attrs = {k: np.array(v) for k, v in attrs.items()}
    triangles = np.array(triangles)
    arm_mask = np.array(arm_mask)
    positions, normals = attrs["POSITION"], attrs["NORMAL"]
    joints, weights = attrs["JOINTS_0"].astype(int), attrs["WEIGHTS_0"]
    mesh, rig = source.load(fixture / "source.blend")
    mapping, height = rest_correspondence(
        mesh, positions, joints, weights, names, triangles
    )
    native_rest = np.array(
        [
            AXES @ np.array(rig.matrix_world @ rig.data.bones[n].matrix_local)
            for n in names
        ]
    )
    report = dict(
        schema_version=1,
        asset_sha256=manifest["sha256"],
        source_sha256=manifest["editable_source_sha256"],
        policy=policy,
        cohort="Exact authored left/right arm region triangles, never positive-weight anatomy inference",
        rest_coherence=coherence(positions, positions, normals, triangles, arm_mask),
        poses=[],
        passed=False,
        visual_acceptance=False,
        consumer_admission=False,
    )
    files = list(capture.glob("*.pose.json"))
    files.sort(key=lambda f: int(f.name.split("-")[-1].split(".")[0]))
    if not files:
        raise ValueError("No exact Walk snapshots")
    for f in files:
        x = json.loads(f.read_text("utf-8-sig"))
        expected = x["AssetSha256"].lower()
        allowed = {manifest["sha256"], manifest["reference_asset_sha256"]}
        if manifest["asset_id"] in (
            "stytch-dummy-cloth-arms-v4",
            "stytch-dummy-cloth-arms-v5",
        ):
            from scripts.author_cloth_arm_surface import ASSET_SHA, ROUNDNESS_ASSET_SHA

            if (
                manifest["reference_asset_sha256"] != ROUNDNESS_ASSET_SHA
                or manifest.get("pose_reference_asset_sha256") != ASSET_SHA
            ):
                raise ValueError("Unverified pose-reference ancestry")
            allowed.add(ASSET_SHA)
        elif manifest["asset_id"] == "stytch-dummy-cloth-arms-v6":
            from scripts.author_cloth_joint_weights import ASSET_SHA, POSE_REFERENCE_SHA

            if (
                manifest["reference_asset_sha256"] != ASSET_SHA
                or manifest.get("pose_reference_asset_sha256") != POSE_REFERENCE_SHA
            ):
                raise ValueError("Unverified fixed-geometry skin pose ancestry")
            allowed.add(POSE_REFERENCE_SHA)
        if expected not in allowed:
            raise ValueError(
                "Pose targets neither this candidate nor its explicit reference"
            )
        if (
            x["MatrixLayout"] != MATRIX_LAYOUT
            or x["PoseConvention"] != POSE_CONVENTION
            or x["SchemaVersion"] != 1
        ):
            raise ValueError("Unsupported capture conventions")
        bones = x["Bones"]
        parents = [b["Parent"] for b in bones]
        indexed = [dict(b, Index=i) for i, b in enumerate(bones)]
        rest = accumulated(indexed, names, parents, "Rest")
        posed = accumulated(indexed, names, parents, "Pose")
        if np.max(abs(native_rest - rest)) > policy["rest_matrix_tolerance"]:
            raise ValueError("Reference/candidate native rests differ")
        if (
            np.max(abs(posed - np.array([matrix(b["SkeletonSpace"]) for b in bones])))
            > 2e-6
        ):
            raise ValueError("Final snapshot local/global matrices disagree")
        if [b.parent.name if b.parent else None for b in rig.data.bones] != [
            names[i] if i >= 0 else None for i in parents
        ]:
            raise ValueError("Native parent mismatch")
        palette = posed @ ib
        raw, rnormal = lbs(palette, positions, normals, joints, weights)
        applied = apply_world_pose(rig, names, rest, posed)
        native, _ = evaluated_native(mesh)
        error = summary(np.linalg.norm(native[mapping] - raw, axis=1))
        passed = (
            error["max"] <= height * policy["native_raw_max_error_in_heights"]
            and applied <= policy["applied_matrix_tolerance"]
        )
        report["poses"].append(
            dict(
                file=f.name,
                pose_sha256=source.digest(f),
                captured_asset_sha256=expected,
                reference_transform_only=expected != manifest["sha256"],
                native_raw_error_m=error,
                applied_matrix_error=applied,
                coherence=coherence(positions, raw, rnormal, triangles, arm_mask),
                passed=bool(passed),
            )
        )
    for bone in rig.pose.bones:
        bone.matrix_basis.identity()
    bpy.context.view_layer.update()
    report["passed"] = all(r["passed"] for r in report["poses"])
    write_json(out / "walk-replay.json", report)
    if source.digest(fixture / "source.blend") != manifest["editable_source_sha256"]:
        raise ValueError("Source file changed")
    if not report["passed"]:
        raise ValueError("Exact Walk source/raw export mismatch; report retained")
    print(
        "Walk source/raw replay PASS",
        len(files),
        "poses",
        max(r["native_raw_error_m"]["max"] for r in report["poses"]),
    )


if __name__ == "__main__":
    main()
