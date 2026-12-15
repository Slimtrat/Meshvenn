"""Bounded, opt-in skin authoring on the immutable ECF4 arm volumes."""

import argparse
from copy import deepcopy
import hashlib
import importlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT / "packages/meshvenn_humanoid/src"))
from meshvenn_humanoid.blender import source
from meshvenn_humanoid.blender.evaluation import make_regions, measure
from meshvenn_humanoid.joint_weights import refine_arm_weights
from meshvenn_humanoid.skinning import Segment
from meshvenn_humanoid.models import LIMITS
from scripts.author_stytch_cloth import api, author_spec, fingerprint
from scripts.author_stytch_doll import source_snapshot
from scripts.audit_cloth_replay import rest_correspondence
from scripts.cloth_lod import write_json, surface
from scripts.cloth_joint_diagnostics import (
    read_surface,
    probe_palettes,
    measure as diagnose,
    compare,
)
from scripts.qualify_cloth_modular import material_signature

ASSET_SHA = "ecf4407bc1c4f37875b27f1ce1e9b1491058b98762b46e84c2e1930f48e6c633"
SOURCE_SHA = "79c953db5295057f24e91ba045562b3bb9cb52370c54490952db27780f71967f"
POSE_REFERENCE_SHA = "2df4fcf7d51efb20fe91d75975f8b61fdf4194ca122fdcbeaab65cfb74b97c29"
POLICY = dict(
    schema_version=1,
    recipe_revision=2,
    max_attempts=4,
    shoulder_fraction=0.30,
    diffusion_steps=64,
    elbow_half_fractions=[0.68, 0.70, 0.71, 0.72],
    native_limits=LIMITS,
    min_shoulder_area_p01=0.30,
    max_shoulder_angle_relative=0.75,
    min_elbow_area_p01=0.20,
    min_elbow_area_relative=1.25,
    max_elbow_angle_increase_deg=0.1,
    max_new_facing_observation_increase=0,
    scope="New fixed-geometry skin source. Frozen finite public probes; no consumer/art/volume/contact certification.",
)


def fail_native(values):
    return {
        k: v
        for k, v in values.items()
        if not np.isfinite(v)
        or (v > LIMITS[k][1] if LIMITS[k][0] == "max" else v < LIMITS[k][1])
    }


def chains(rig):
    return {
        n: Segment(tuple(b.head_local), tuple(b.tail_local))
        for n, b in rig.data.bones.items()
        if n.startswith(("upper_arm.", "forearm.", "hand."))
    }


def export_bundle(mesh, rig, fixture, out, report):
    """Use the production authored-source/export ports, retaining the native contract."""
    plan = deepcopy(
        json.loads((fixture / "partition-authoring.json").read_text("utf-8"))
    )
    plan["source_blend_sha256"] = SOURCE_SHA
    plan["source_surface_sha256"] = fingerprint(mesh)
    spec, anchors, normalization = author_spec(mesh, rig, plan, SOURCE_SHA)
    write_json(out / "partition-authoring.json", plan)
    write_json(out / "authoring.json", spec.to_dict())
    g, p = api("core.geometry_contracts"), api("core.pipeline_contracts")
    geometry = g.GeometrySurfaceOutput(
        mesh,
        SimpleNamespace(material_views=None),
        api("implementations.glb_export.modular_source")._projection_space(mesh),
        "native-visual-hull",
        normalization=normalization,
    )
    rig_output = api("core.rig_contracts").RigOutput(
        geometry,
        mesh,
        rig,
        "canonical-biped-v2",
        {b.name: b.name for b in rig.data.bones},
        "owned-joint-weights-v1",
    )
    context = p.PipelineContext(
        scene=bpy.context.scene,
        metadata=dict(
            export_output_path=str(out / "character.glb"),
            export_overwrite_existing=False,
            export_validate_roundtrip=True,
            export_modular_spec=spec,
        ),
    )
    context.set_output(p.PipelineStage.GEOMETRY, geometry)
    context.set_output(p.PipelineStage.RIG, rig_output)
    api("implementations.glb_export.face_authoring").load_face_ownership(
        mesh, spec, replace_existing=True
    )
    api("implementations.authored_source").prepare_authored_source(
        context, replace_existing=True
    )
    expected = source_snapshot(mesh, rig)
    result = (
        api("implementations.glb_export").GLBExportImplementation().execute(context)
    )
    if not result.success:
        raise ValueError(result.message)
    if expected != source_snapshot(mesh, rig):
        raise ValueError("Export changed the newly authored source authority")
    if material_signature(out / "character.glb") != material_signature(
        fixture / "character.glb"
    ):
        raise ValueError("Weight variant changed embedded maps/PBR semantics")
    settings = bpy.context.scene.bpt_settings
    settings.export_modular_character = True
    settings.export_modular_manifest_path = "//authoring.json"
    settings.export_output_path = "//character.glb"
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "source.blend"), compress=True)
    document, _ = api("implementations.glb_export.modular_gltf").read_glb(
        out / "character.glb"
    )
    parent = json.loads((fixture / "manifest.json").read_text("utf-8"))
    manifest = dict(
        parent,
        asset_id="stytch-dummy-cloth-arms-v6",
        variant="owned-joint-weights-v1",
        sha256=source.digest(out / "character.glb"),
        editable_source_sha256=source.digest(out / "source.blend"),
        reference_asset_sha256=ASSET_SHA,
        reference_source_sha256=SOURCE_SHA,
        pose_reference_asset_sha256=POSE_REFERENCE_SHA,
        weight_authoring=report,
        weights_and_native_rig_preserved=False,
        geometry_and_native_rig_preserved=True,
        weights_changed_intentionally=True,
        export_roundtrip=result.metadata["roundtrip"],
        socket_authoring=anchors,
        contract=document["asset"]["extras"]["meshvenn_modular_character"],
        normalization=normalization.to_dict(),
        selected=False,
        visual_acceptance=False,
        consumer_admission=False,
        scope="New owned arm skin source on exact ECF4 geometry. No consumer receipt/default/contact/rights transfer.",
    )
    # Do not present the parent's shape-authoring report as this operation's evidence.
    manifest.pop("surface_authoring", None)
    write_json(out / "manifest.json", manifest)
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fixture", type=Path, default=ROOT / "example/v2/modular/StytchDummyClothLoft"
    )
    parser.add_argument("--output", type=Path, required=True)
    a = parser.parse_args(
        argv if argv is not None else sys.argv[sys.argv.index("--") + 1 :]
    )
    fixture, out = a.fixture.resolve(strict=True), a.output.resolve()
    if (
        source.digest(fixture / "character.glb") != ASSET_SHA
        or source.digest(fixture / "source.blend") != SOURCE_SHA
    ):
        raise ValueError("This recipe requires the exact immutable ECF4 source")
    out.mkdir(parents=True, exist_ok=False)
    write_json(out / "budget.json", POLICY)
    policy_sha = hashlib.sha256(json.dumps(POLICY, sort_keys=True).encode()).hexdigest()
    raw = read_surface(fixture / "character.glb")
    palettes = probe_palettes(raw)
    baseline = diagnose(raw, palettes)
    journal = dict(
        schema_version=1,
        policy_sha256=policy_sha,
        source_sha256=SOURCE_SHA,
        asset_sha256=ASSET_SHA,
        attempts=[],
        selected_attempt=None,
        passed=False,
    )
    write_json(out / "loop.json", journal)
    package = importlib.import_module(ROOT.name)
    package.register()
    try:
        mesh, rig = source.load(fixture / "source.blend")
        before = source_snapshot(mesh, rig)
        points, triangles = surface(mesh)
        polygons = [tuple(f.vertices) for f in mesh.data.polygons]
        spec = api("core.modular_character").ModularCharacterSpec.from_dict(
            json.loads((fixture / "authoring.json").read_text("utf-8"))
        )
        if fingerprint(mesh) != spec.ownership_source_sha256[mesh.name]:
            raise ValueError("Stale frozen ownership")
        if (
            api("implementations.glb_export.face_authoring").spec_from_face_ownership(
                mesh, spec
            )
            != spec
        ):
            raise ValueError(
                "Saved source face edits differ from the frozen declaration"
            )
        owners = spec.ownership[mesh.name]
        original = source.weights(mesh)
        bones = chains(rig)
        attrs = raw["attributes"]
        mapping, _ = rest_correspondence(
            mesh,
            attrs["POSITION"],
            attrs["JOINTS_0"].astype(int),
            attrs["WEIGHTS_0"],
            raw["names"],
            raw["triangles"],
        )
        fixed_regions = make_regions(mesh, rig, points)
        accepted = []
        for index, fraction in enumerate(POLICY["elbow_half_fractions"]):
            rows, recipe = refine_arm_weights(
                points,
                polygons,
                owners,
                original,
                bones,
                shoulder_fraction=POLICY["shoulder_fraction"],
                diffusion_steps=POLICY["diffusion_steps"],
                elbow_half_fraction=fraction,
            )
            source.apply_weights(mesh, rows)
            bpy.context.view_layer.update()
            current = source_snapshot(mesh, rig)
            changed = [k for k in before if k != "weights" and before[k] != current[k]]
            if changed:
                raise ValueError(
                    "Source authority changed outside weights: " + str(changed)
                )
            values, evidence = measure(mesh, rig, fixed_regions, triangles=triangles)
            failed = fail_native(values)
            dense = np.array([[row.get(n, 0) for n in raw["names"]] for row in rows])[
                mapping
            ]
            diagnostics = diagnose(raw, palettes, dense_weights=dense)
            comparison = compare(baseline, diagnostics)
            passed = not failed and comparison["passed"]
            entry = dict(
                index=index,
                recipe=recipe,
                native=values,
                native_evidence=evidence,
                native_failures=failed,
                diagnostic_checks=comparison,
                diagnostics=diagnostics,
                passed=passed,
                score=min(
                    diagnostics[s + "-elbow"]["min_area_p01"] for s in ("L", "R")
                ),
            )
            journal["attempts"].append(entry)
            write_json(out / "loop.json", journal)
            print(
                "ATTEMPT",
                index,
                "PASS" if passed else "REJECT",
                failed,
                comparison["checks"],
                flush=True,
            )
            if passed:
                accepted.append((entry["score"], index, rows, recipe))
        if not accepted:
            raise ValueError(
                "No fully passing candidate; loop retained, no bundle selected"
            )
        _, index, rows, recipe = max(accepted, key=lambda v: (v[0], -v[1]))
        source.apply_weights(mesh, rows)
        bpy.context.view_layer.update()
        mesh["meshvenn_joint_weight_authoring"] = json.dumps(recipe, sort_keys=True)
        manifest = export_bundle(mesh, rig, fixture, out, recipe)
        final = read_surface(out / "character.glb")
        # Fresh probes are not used to rank or tune the finite development attempts.
        fresh = probe_palettes(raw, fresh=True)
        reference = diagnose(raw, fresh)
        candidate = diagnose(final, fresh)
        fresh_check = compare(reference, candidate)
        write_json(
            out / "fresh-probes.json",
            dict(
                schema_version=1,
                asset_sha256=manifest["sha256"],
                pose_count=len(fresh),
                reference=reference,
                candidate=candidate,
                comparison=fresh_check,
                used_for_ranking=False,
                visual_acceptance=False,
                consumer_admission=False,
            ),
        )
        journal.update(
            selected_attempt=index if fresh_check["passed"] else None,
            passed=fresh_check["passed"],
        )
        write_json(out / "loop.json", journal)
        if not fresh_check["passed"]:
            raise ValueError(
                "Fresh probe qualification failed; exported candidate retained but not selected"
            )
        if source.digest(fixture / "source.blend") != SOURCE_SHA:
            raise ValueError("Immutable input changed")
        print(
            "JOINT SOURCE PASS",
            manifest["sha256"],
            manifest["editable_source_sha256"],
            flush=True,
        )
    finally:
        package.unregister()


if __name__ == "__main__":
    main()
