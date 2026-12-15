"""Independent geometry/rig protection, new skin measurements and No Rebuild."""

import argparse
import hashlib
import importlib
import json
from pathlib import Path
import sys
import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT / "packages/meshvenn_humanoid/src"))
from meshvenn_humanoid.blender import source
from scripts.author_stytch_doll import source_snapshot
from scripts.author_stytch_cloth import api
from scripts.author_cloth_joint_weights import (
    ASSET_SHA,
    SOURCE_SHA,
    POLICY,
    fail_native,
)
from scripts.cloth_joint_diagnostics import (
    read_surface,
    probe_palettes,
    measure,
    compare,
)
from scripts.qualify_cloth_modular import glb_surfaces, material_signature
from scripts.cloth_lod import write_json
from scripts.audit_cloth_replay import rest_correspondence


def protection(reference, candidate):
    """Independent bounds, not replay of the authoring weight recipe."""
    old_mesh, old_rig = source.load(reference / "source.blend")
    before = source_snapshot(old_mesh, old_rig)
    old_rows = source.weights(old_mesh)
    points = np.array([tuple(v.co) for v in old_mesh.data.vertices])
    bones = {
        b.name: (np.array(b.head_local), np.array(b.tail_local))
        for b in old_rig.data.bones
    }
    old_spec = json.loads((reference / "authoring.json").read_text("utf-8"))
    mesh, rig = source.load(candidate / "source.blend")
    after = source_snapshot(mesh, rig)
    rows = source.weights(mesh)
    new_spec = json.loads((candidate / "authoring.json").read_text("utf-8"))
    changed = [k for k in before if k != "weights" and before[k] != after[k]]
    if changed or old_spec["ownership"] != new_spec["ownership"]:
        raise ValueError(
            "Weight variant changed protected source authority: " + str(changed)
        )
    own = [set() for _ in points]
    for face, role in zip(mesh.data.polygons, new_spec["ownership"][mesh.name]):
        for i in face.vertices:
            own[i].add(role)
    allowed = set()
    shoulder = set()
    locked = []
    for side, role in (("L", "left-arm"), ("R", "right-arm")):
        a, b = bones["upper_arm." + side]
        lu = np.linalg.norm(b - a)
        c, d = bones["forearm." + side]
        lf = np.linalg.norm(d - c)
        s = (points - a) @ ((b - a) / lu)
        ids = {
            i for i in range(len(points)) if own[i] == {role} and s[i] < lu + 0.80 * lf
        }
        allowed.update(ids)
        proximal = {i for i in ids if s[i] < 0.30 * lu}
        shoulder.update(proximal)
        for i in proximal:
            for name in ("forearm." + side, "hand." + side):
                if rows[i].get(name, 0) != old_rows[i].get(name, 0):
                    raise ValueError("Elbow/wrist influence leaked into shoulder")
    altered = [i for i, (a, b) in enumerate(zip(old_rows, rows)) if a != b]
    if not altered or any(i not in allowed for i in altered):
        raise ValueError("Skin changes escaped exclusive pre-wrist arm ownership")
    if any(
        not r
        or len(r) > 4
        or min(r.values()) <= 0
        or not all(np.isfinite(v) for v in r.values())
        or abs(sum(r.values()) - 1) > 2e-6
        for r in rows
    ):
        raise ValueError("Invalid native influence rows")
    return dict(
        changed_weight_rows=len(altered),
        protected_rows=len(rows) - len(allowed),
        protected_row_changes=0,
        geometry_uv_normals_maps_rest_rig_exact=True,
        locked_distal_shoulder_influences_exact=True,
    )


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fixture", type=Path, required=True)
    p.add_argument(
        "--reference",
        type=Path,
        default=ROOT / "example/v2/modular/StytchDummyClothLoft",
    )
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args(argv if argv is not None else sys.argv[sys.argv.index("--") + 1 :])
    fixture, reference, out = (
        a.fixture.resolve(strict=True),
        a.reference.resolve(strict=True),
        a.output.resolve(),
    )
    out.mkdir(parents=True, exist_ok=False)
    m = json.loads((fixture / "manifest.json").read_text("utf-8"))
    if (
        source.digest(reference / "character.glb") != ASSET_SHA
        or source.digest(reference / "source.blend") != SOURCE_SHA
        or source.digest(fixture / "character.glb") != m["sha256"]
        or source.digest(fixture / "source.blend") != m["editable_source_sha256"]
        or m["reference_asset_sha256"] != ASSET_SHA
        or m["reference_source_sha256"] != SOURCE_SHA
        or m["asset_id"] != "stytch-dummy-cloth-arms-v6"
        or any(m[k] for k in ("selected", "visual_acceptance", "consumer_admission"))
    ):
        raise ValueError("Immutable skin family/identity mismatch")
    protected = protection(reference, fixture)
    raw, new = read_surface(reference / "character.glb"), read_surface(
        fixture / "character.glb"
    )
    if (
        raw["names"] != new["names"]
        or raw["frames"] != new["frames"]
        or raw["node_structure"] != new["node_structure"]
        or not np.array_equal(raw["inverse_bind"], new["inverse_bind"])
    ):
        raise ValueError("Native joint identities/rests changed")
    if (
        not np.array_equal(raw["triangles"], new["triangles"])
        or not np.array_equal(raw["roles"], new["roles"])
        or raw["attributes"].keys() != new["attributes"].keys()
        or any(
            not np.array_equal(raw["attributes"][k], new["attributes"][k])
            for k in raw["attributes"]
            if k not in ("JOINTS_0", "WEIGHTS_0")
        )
    ):
        raise ValueError(
            "Delivered GLB changed fixed geometry, normals, UVs or topology"
        )
    mesh, rig = source.load(fixture / "source.blend")
    attrs = new["attributes"]
    mapping, _ = rest_correspondence(
        mesh,
        attrs["POSITION"],
        attrs["JOINTS_0"].astype(int),
        attrs["WEIGHTS_0"],
        new["names"],
        new["triangles"],
    )
    protected["raw_source_weight_correspondences"] = len(mapping)
    comparisons = {}
    for fresh in (False, True):
        palettes = probe_palettes(raw, fresh=fresh)
        before, after = measure(raw, palettes), measure(new, palettes)
        comparisons["fresh" if fresh else "development"] = dict(
            pose_count=len(palettes),
            reference=before,
            candidate=after,
            comparison=compare(before, after),
        )
    _, values, evidence = glb_surfaces(fixture / "character.glb")
    failures = fail_native(values)
    package = importlib.import_module(ROOT.name)
    package.register()
    try:
        mesh, rig = source.load(fixture / "source.blend")
        expected = source_snapshot(mesh, rig)
        settings = bpy.context.scene.bpt_settings
        settings.export_modular_character = True
        settings.export_modular_manifest_path = str(fixture / "authoring.json")
        settings.export_output_path = str(out / "reexport.glb")
        settings.export_overwrite_existing = False
        if bpy.ops.bpt.export_existing_modular_source() != {"FINISHED"}:
            raise ValueError("No Rebuild failed")
        if source_snapshot(mesh, rig) != expected:
            raise ValueError("No Rebuild changed the authored skin source")
    finally:
        package.unregister()
    materials = material_signature(reference / "character.glb")
    if any(
        material_signature(f) != materials
        for f in (fixture / "character.glb", out / "reexport.glb")
    ):
        raise ValueError("Embedded images or PBR semantics changed")
    reexport = read_surface(out / "reexport.glb")
    if (
        reexport["names"] != new["names"]
        or reexport["frames"] != new["frames"]
        or reexport["node_structure"] != new["node_structure"]
        or not np.array_equal(reexport["inverse_bind"], new["inverse_bind"])
        or not np.array_equal(reexport["triangles"], new["triangles"])
        or any(
            reexport["attributes"][k].shape != new["attributes"][k].shape
            or np.max(abs(reexport["attributes"][k] - new["attributes"][k])) > 2e-6
            for k in new["attributes"]
        )
    ):
        raise ValueError("Delivered GLB differs from its reopened authoritative source")
    g, _ = api("implementations.glb_export.modular_gltf").read_glb(
        fixture / "character.glb"
    )
    structural = (
        len(g["meshes"]) == 5
        and len(g["skins"]) == 1
        and len(g["skins"][0]["joints"]) == 18
        and len(m["contract"]["spec"]["sockets"]) == 8
        and sum(
            g["accessors"][p["indices"]]["count"] // 3
            for mesh in g["meshes"]
            for p in mesh["primitives"]
        )
        == 17512
        and not g.get("animations")
        and m["normalization"]
        == json.loads((reference / "manifest.json").read_text("utf-8"))["normalization"]
    )
    passed = (
        not failures
        and structural
        and all(v["comparison"]["passed"] for v in comparisons.values())
    )
    report = dict(
        schema_version=1,
        asset_sha256=m["sha256"],
        source_sha256=m["editable_source_sha256"],
        reference_sha256=ASSET_SHA,
        policy=POLICY,
        protection=protected,
        native=values,
        native_failures=failures,
        native_evidence=evidence,
        no_rebuild_passed=True,
        structural_contract_passed=structural,
        comparisons=comparisons,
        passed=passed,
        visual_acceptance=False,
        consumer_admission=False,
    )
    write_json(out / "qualification.json", report)
    if source.digest(fixture / "source.blend") != m["editable_source_sha256"]:
        raise ValueError("Input source bytes changed")
    if not passed:
        raise ValueError("Joint source qualification failed; report retained")
    print("JOINT QUALIFICATION PASS", m["sha256"], flush=True)


if __name__ == "__main__":
    main()
