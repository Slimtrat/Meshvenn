"""Explicit new cloth source variant with coherent arm depth, never a LOD repair."""

from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import importlib
import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace

import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT / "packages/meshvenn_humanoid/src"))
from meshvenn_humanoid.blender import source
from meshvenn_humanoid.blender.evaluation import make_regions, measure
from meshvenn_humanoid.models import LIMITS
from meshvenn_humanoid.skinning import Segment
from meshvenn_humanoid.surface import round_arm_sections
from meshvenn_humanoid.roundness import round_arm_panels
from meshvenn_humanoid.loft import loft_arm_volumes
from scripts.author_stytch_cloth import api, author_spec, fingerprint
from scripts.author_stytch_doll import source_snapshot
from scripts.cloth_lod import write_json, surface
from scripts.qualify_cloth_modular import material_signature

SOURCE_SHA = "5cd525a32008ca0b9b5c92562cc4c7bc8d22baf2562fd368332b875b015e207d"
ASSET_SHA = "2df4fcf7d51efb20fe91d75975f8b61fdf4194ca122fdcbeaab65cfb74b97c29"
POLICY = dict(
    schema_version=1,
    max_triangles=18000,
    max_source_displacement_m=0.10,
    max_front_projection_error_m=0.001,
    max_height_error_m=1e-7,
    max_protected_vertex_changes=0,
    max_distal_section_ratio=1.4,
    native_limits=LIMITS,
    scope="Intentional source shape authoring; old LOD 5mm approximation budget is not reinterpreted or relaxed",
)
ROUNDNESS_SOURCE_SHA = (
    "342bd3dec7c097b909846298597e2f8d1857a27c8e55531063daa75bf1a890e6"
)
ROUNDNESS_ASSET_SHA = "723a2432e3d1cbc7ebe1a91a260cccd35064a030cda29ea1d3d268116498b24f"
ROUNDNESS_POLICY = dict(
    POLICY,
    max_source_displacement_m=0.02,
    min_mean_panel_excess_reduction=0.10,
    scope="New local arm panel authoring relative to immutable 723A; prior shape and LOD budgets remain unchanged",
)
LOFT_POLICY = dict(
    POLICY,
    max_source_displacement_m=0.045,
    max_front_projection_error_m=0.035,
    max_height_error_m=0.035,
    min_observed_front_displacement_m=0.01,
    min_front_arm_silhouette_change=0.08,
    scope="New native arm volume loft relative to 723A, with intentional front silhouette change; older depth-only and LOD budgets retain their scope",
)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fixture", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--target-ratio", type=float, default=1.05)
    p.add_argument("--contour-strength", type=float, default=0.5)
    p.add_argument(
        "--surface-policy",
        choices=("depth-contour-v3", "panel-roundness-v4", "arm-loft-v5"),
        default="depth-contour-v3",
    )
    p.add_argument("--panel-strength", type=float, default=0.65)
    p.add_argument("--loft-strength", type=float, default=0.85)
    a = p.parse_args(argv if argv is not None else sys.argv[sys.argv.index("--") + 1 :])
    refinement = a.surface_policy != "depth-contour-v3"
    loft = a.surface_policy == "arm-loft-v5"
    fixture = (
        a.fixture
        or ROOT
        / "example/v2/modular"
        / ("StytchDummyClothArms" if refinement else "StytchDummyCloth")
    ).resolve(strict=True)
    source_sha, asset_sha = (
        (ROUNDNESS_SOURCE_SHA, ROUNDNESS_ASSET_SHA)
        if refinement
        else (SOURCE_SHA, ASSET_SHA)
    )
    policy = LOFT_POLICY if loft else (ROUNDNESS_POLICY if refinement else POLICY)
    recipe_policy = (
        dict(policy, loft_strength=a.loft_strength)
        if loft
        else (
            dict(policy, panel_strength=a.panel_strength)
            if refinement
            else dict(
                policy, target_ratio=a.target_ratio, contour_strength=a.contour_strength
            )
        )
    )
    out = a.output.resolve()
    if (
        source.digest(fixture / "source.blend") != source_sha
        or source.digest(fixture / "character.glb") != asset_sha
    ):
        raise ValueError(
            "This cloth variant only applies to the exact frozen modular source"
        )
    out.mkdir(parents=True, exist_ok=False)
    write_json(
        out / "budget.json",
        recipe_policy,
    )
    package = importlib.import_module(ROOT.name)
    package.register()
    try:
        mesh, rig = source.load(fixture / "source.blend")
        before = source_snapshot(mesh, rig)
        points, triangles = surface(mesh)
        old_spec = api("core.modular_character").ModularCharacterSpec.from_dict(
            json.loads((fixture / "authoring.json").read_text("utf-8"))
        )
        if old_spec.ownership_source_sha256[mesh.name] != fingerprint(mesh):
            raise ValueError("Frozen face ownership is stale before source authoring")
        face_editor = api("implementations.glb_export.face_authoring")
        if face_editor.spec_from_face_ownership(mesh, old_spec) != old_spec:
            raise ValueError(
                "Saved source face edits differ from the frozen declaration"
            )
        # Explicit new-source authoring: retire only the verified owned layer
        # before editing positions, then load a new hash-bound declaration.
        mesh.data.attributes.remove(mesh.data.attributes[face_editor.ATTRIBUTE])
        del mesh[face_editor.STATE_KEY]
        regions = make_regions(mesh, rig, points)
        to_mesh = mesh.matrix_world.inverted() @ rig.matrix_world
        chains = {
            role: tuple(
                Segment(
                    tuple(to_mesh @ rig.data.bones[n + "." + side].head_local),
                    tuple(to_mesh @ rig.data.bones[n + "." + side].tail_local),
                )
                for n in ("upper_arm", "forearm", "hand")
            )
            for role, side in (("left-arm", "L"), ("right-arm", "R"))
        }
        original_local = [tuple(v.co) for v in mesh.data.vertices]
        if loft:
            edited, shape = loft_arm_volumes(
                original_local,
                [tuple(f.vertices) for f in mesh.data.polygons],
                old_spec.ownership[mesh.name],
                chains,
                strength=a.loft_strength,
                max_displacement=policy["max_source_displacement_m"] - 1e-6,
                max_front_displacement=policy["max_front_projection_error_m"] - 1e-6,
            )
        elif refinement:
            edited, shape = round_arm_panels(
                original_local,
                [tuple(f.vertices) for f in mesh.data.polygons],
                old_spec.ownership[mesh.name],
                chains,
                strength=a.panel_strength,
                max_displacement=policy["max_source_displacement_m"] - 1e-6,
            )
        else:
            edited, shape = round_arm_sections(
                original_local,
                [tuple(f.vertices) for f in mesh.data.polygons],
                old_spec.ownership[mesh.name],
                chains,
                target_ratio=a.target_ratio,
                contour_strength=a.contour_strength,
                max_displacement=policy["max_source_displacement_m"] - 1e-6,
            )
        for vertex, point in zip(mesh.data.vertices, edited):
            vertex.co = point
        mesh.data.update()
        # New source geometry owns its new rest normals; no posed-normal repair.
        if mesh.data.has_custom_normals:
            mesh.data.normals_split_custom_set([(0, 0, 0)] * len(mesh.data.loops))
        bpy.context.view_layer.update()
        after = source_snapshot(mesh, rig)
        preserved = (
            "world",
            "groups",
            "weights",
            "uv",
            "colors",
            "face_materials",
            "material_pixels",
            "material_signatures",
            "rig_world",
            "bones",
        )
        changes = [k for k in preserved if before[k] != after[k]]
        current = surface(mesh)
        if current[1] != triangles:
            raise ValueError("Source authoring changed topology")
        displacement = max(math.dist(a, b) for a, b in zip(points, current[0]))
        front_error = max(
            math.hypot(a[0] - b[0], a[2] - b[2]) for a, b in zip(points, current[0])
        )
        height_error = max(abs(a[2] - b[2]) for a, b in zip(points, current[0]))
        native, evidence = measure(mesh, rig, regions, triangles=triangles)
        failures = {
            k: v
            for k, v in native.items()
            if (v > LIMITS[k][1] if LIMITS[k][0] == "max" else v < LIMITS[k][1])
        }
        sections = [s for r in shape["regions"].values() for s in r["sections"]]
        checks = dict(
            authority_preserved=not changes,
            triangle_budget=len(triangles) <= policy["max_triangles"],
            source_displacement=displacement <= policy["max_source_displacement_m"],
            front_projection=front_error <= policy["max_front_projection_error_m"],
            height=height_error <= policy["max_height_error_m"],
            protected_vertices=shape["protected_position_changes"] == 0,
            arm_sections=bool(sections)
            and max(s["after_ratio"] for s in sections)
            <= policy["max_distal_section_ratio"],
            native_profile=not failures,
        )
        if loft:
            checks["front_profile_change"] = all(
                r["max_front_displacement_m"]
                >= policy["min_observed_front_displacement_m"]
                for r in shape["regions"].values()
            )
        elif refinement:
            checks["panel_roundness"] = all(
                r["before_mean_excess85"] > 0
                and r["after_mean_excess85"]
                <= r["before_mean_excess85"]
                * (1 - policy["min_mean_panel_excess_reduction"])
                for r in shape["regions"].values()
            )
        report = dict(
            policy=recipe_policy,
            reference_asset_sha256=asset_sha,
            reference_source_sha256=source_sha,
            shape=shape,
            max_displacement_m=displacement,
            max_front_projection_error_m=front_error,
            max_height_error_m=height_error,
            unexpected_authority_changes=changes,
            native_profile=native,
            native_evidence=evidence,
            failed_native_checks=failures,
            checks=checks,
            passed=all(checks.values()),
            visual_acceptance=False,
            consumer_admission=False,
        )
        write_json(out / "surface-authoring.json", report)
        if not report["passed"]:
            bpy.ops.wm.save_as_mainfile(
                filepath=str(out / "rejected-source.blend"), compress=True
            )
            raise ValueError(
                "Source surface candidate rejected; report and source retained"
            )
        if "meshvenn_cloth_lod" in mesh:
            mesh["meshvenn_parent_cloth_lod"] = mesh["meshvenn_cloth_lod"]
            del mesh["meshvenn_cloth_lod"]
        mesh["meshvenn_humanoid_surface_authoring"] = json.dumps(
            report, sort_keys=True, allow_nan=False
        )
        plan = deepcopy(
            json.loads((fixture / "partition-authoring.json").read_text("utf-8"))
        )
        plan["source_blend_sha256"] = source_sha
        plan["source_surface_sha256"] = fingerprint(mesh)
        plan["scope"] = (
            "Same frozen face/landmark indices, explicitly rebound to newly authored arm surface"
        )
        spec, anchors, normalization = author_spec(mesh, rig, plan, source_sha)
        write_json(out / "partition-authoring.json", plan)
        write_json(out / "authoring.json", spec.to_dict())
        g = api("core.geometry_contracts")
        p = api("core.pipeline_contracts")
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
            shape["algorithm"],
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
        face_editor.load_face_ownership(mesh, spec)
        api("implementations.authored_source").prepare_authored_source(
            context, replace_existing=True
        )
        expected = source_snapshot(mesh, rig)
        result = (
            api("implementations.glb_export").GLBExportImplementation().execute(context)
        )
        if not result.success:
            raise RuntimeError(result.message)
        if expected != source_snapshot(mesh, rig):
            raise ValueError("Export changed newly authored source authority")
        if material_signature(out / "character.glb") != material_signature(
            fixture / "character.glb"
        ):
            raise ValueError("Source variant changed embedded images or PBR semantics")
        settings = bpy.context.scene.bpt_settings
        settings.export_modular_character = True
        settings.export_modular_manifest_path = "//authoring.json"
        settings.export_output_path = "//character.glb"
        bpy.ops.wm.save_as_mainfile(filepath=str(out / "source.blend"), compress=True)
        document, _ = api("implementations.glb_export.modular_gltf").read_glb(
            out / "character.glb"
        )
        manifest = dict(
            schema_version=1,
            asset_id=(
                "stytch-dummy-cloth-arms-v5"
                if loft
                else (
                    "stytch-dummy-cloth-arms-v4"
                    if refinement
                    else "stytch-dummy-cloth-arms-v3"
                )
            ),
            variant=(
                f"native-volume-loft-{round(a.loft_strength*100):03d}"
                if loft
                else (
                    f"panel-roundness-{round(a.panel_strength*100):03d}"
                    if refinement
                    else f"rounded-contour-{round(a.target_ratio*100):03d}-{round(a.contour_strength*100):03d}"
                )
            ),
            artifact="character.glb",
            sha256=source.digest(out / "character.glb"),
            editable_source="source.blend",
            editable_source_sha256=source.digest(out / "source.blend"),
            reference_asset_sha256=asset_sha,
            reference_source_sha256=source_sha,
            triangle_count=len(triangles),
            triangle_budget=18000,
            native_joint_count=18,
            normalization=normalization.to_dict(),
            contract=document["asset"]["extras"]["meshvenn_modular_character"],
            socket_authoring=anchors,
            surface_authoring=report,
            export_roundtrip=result.metadata["roundtrip"],
            source_authority_unchanged_by_export=True,
            embedded_maps_and_pbr_preserved=True,
            weights_and_native_rig_preserved=True,
            selected=False,
            visual_acceptance=False,
            consumer_admission=False,
            contact_qualified=False,
            collision_proxies=None,
            rights=dict(
                explicit_asset_family_grant_recorded=False, consumer_review="pending"
            ),
            scope="New intentional source shape, not an approximation of the old flattened surface; consumer replay/visual review required",
        )
        if refinement:
            manifest["pose_reference_asset_sha256"] = ASSET_SHA
        write_json(out / "manifest.json", manifest)
        if source.digest(fixture / "source.blend") != source_sha:
            raise ValueError("Frozen input changed")
        print(
            "NEW SOURCE",
            manifest["sha256"],
            manifest["editable_source_sha256"],
            flush=True,
        )
    finally:
        package.unregister()


if __name__ == "__main__":
    main()
