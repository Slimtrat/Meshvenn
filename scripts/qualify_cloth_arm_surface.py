"""Independent immutable-source and No Rebuild gates for authored arm depth."""

import argparse, json, math, sys
from pathlib import Path
import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT / "packages/meshvenn_humanoid/src"))
from meshvenn_humanoid.blender import source
from meshvenn_humanoid.models import LIMITS
from meshvenn_humanoid.observations import surface_observations
from scripts.author_stytch_cloth import api
from scripts.author_stytch_doll import source_snapshot
from scripts.author_cloth_arm_surface import (
    SOURCE_SHA,
    ASSET_SHA,
    POLICY,
    ROUNDNESS_SOURCE_SHA,
    ROUNDNESS_ASSET_SHA,
    ROUNDNESS_POLICY,
    LOFT_POLICY,
)
from meshvenn_humanoid.skinning import Segment
from meshvenn_humanoid.roundness import arm_sections, section_quality
from scripts.cloth_lod import write_json, surface
from scripts.qualify_cloth_modular import glb_surfaces, material_signature


def load_authority(path):
    mesh, rig = source.load(path)
    return source_snapshot(mesh, rig), surface(mesh), mesh, rig


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fixture", type=Path, required=True)
    p.add_argument("--reference", type=Path)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args(argv if argv is not None else sys.argv[sys.argv.index("--") + 1 :])
    fixture, out = (
        a.fixture.resolve(strict=True),
        a.output.resolve(),
    )
    out.mkdir(exist_ok=False, parents=True)
    manifest = json.loads((fixture / "manifest.json").read_text("utf-8"))
    loft = manifest["asset_id"] == "stytch-dummy-cloth-arms-v5"
    refinement = manifest["asset_id"] in (
        "stytch-dummy-cloth-arms-v4",
        "stytch-dummy-cloth-arms-v5",
    )
    reference = (
        a.reference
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
    write_json(out / "budget.json", policy)
    if (
        source.digest(reference / "source.blend") != source_sha
        or source.digest(reference / "character.glb") != asset_sha
    ):
        raise ValueError("Frozen reference changed")
    if (
        source.digest(fixture / "source.blend") != manifest["editable_source_sha256"]
        or source.digest(fixture / "character.glb") != manifest["sha256"]
    ):
        raise ValueError("New bundle changed")
    if (
        manifest["reference_asset_sha256"] != asset_sha
        or manifest["reference_source_sha256"] != source_sha
        or any(
            manifest[k] for k in ("selected", "visual_acceptance", "consumer_admission")
        )
    ):
        raise ValueError("Wrong source variant/admission status")
    before, original, _, _ = load_authority(reference / "source.blend")
    after, current, mesh, rig = load_authority(fixture / "source.blend")
    old_spec = api("core.modular_character").ModularCharacterSpec.from_dict(
        json.loads((reference / "authoring.json").read_text("utf-8"))
    )
    new_spec = api("core.modular_character").ModularCharacterSpec.from_dict(
        json.loads((fixture / "authoring.json").read_text("utf-8"))
    )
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
    if changes or original[1] != current[1] or old_spec.ownership != new_spec.ownership:
        raise ValueError(
            "New source changed protected authority, topology or ownership"
        )
    incidence = [set() for _ in original[0]]
    for polygon, owner in zip(mesh.data.polygons, new_spec.ownership[mesh.name]):
        for i in polygon.vertices:
            incidence[i].add(owner)
    protected = [
        i for i, r in enumerate(incidence) if r not in ({"left-arm"}, {"right-arm"})
    ]
    roundness = None
    if refinement:
        chains = {
            role: tuple(
                Segment(
                    tuple(rig.matrix_world @ rig.data.bones[n + "." + side].head_local),
                    tuple(rig.matrix_world @ rig.data.bones[n + "." + side].tail_local),
                )
                for n in ("upper_arm", "forearm", "hand")
            )
            for role, side in (("left-arm", "L"), ("right-arm", "R"))
        }
        frames = arm_sections(
            original[0],
            [tuple(f.vertices) for f in mesh.data.polygons],
            old_spec.ownership[mesh.name],
            chains,
        )
        protected = sorted(
            set(protected)
            | {
                i
                for frame in frames.values()
                for i in frame["exclusive"]
                if frame["coordinates"][i][0] >= frame["wrist"]
            }
        )
        if not loft:
            old_quality, new_quality = section_quality(
                original[0], frames
            ), section_quality(current[0], frames)
            if not all(
                new_quality[r]["mean_excess85"]
                <= old_quality[r]["mean_excess85"]
                * (1 - policy["min_mean_panel_excess_reduction"])
                for r in frames
            ):
                raise ValueError(
                    "Local section roundness did not improve within the frozen policy"
                )
            roundness = dict(reference=old_quality, candidate=new_quality)
    protected_error = max(math.dist(original[0][i], current[0][i]) for i in protected)
    front_error = max(
        math.hypot(a[0] - b[0], a[2] - b[2]) for a, b in zip(original[0], current[0])
    )
    move = max(math.dist(a, b) for a, b in zip(original[0], current[0]))
    original_surface = surface_observations(*original)
    current_surface = surface_observations(*current)
    for key in ("boundary_edges", "nonmanifold_edges", "degenerate_triangles"):
        if current_surface[key] > original_surface[key]:
            raise ValueError(
                "Surface authoring introduced a new topology observation: " + key
            )
    if (
        protected_error != 0
        or (
            front_error > policy["max_front_projection_error_m"]
            if loft
            else front_error != 0
        )
        or not 0 < move <= policy["max_source_displacement_m"]
    ):
        raise ValueError("Source change escaped its explicit arm authoring scope")
    if loft and not all(
        max(abs(original[0][i][2] - current[0][i][2]) for i in f["exclusive"])
        >= policy["min_observed_front_displacement_m"]
        for f in frames.values()
    ):
        raise ValueError(
            "Native arm loft did not produce the required frontal profile change"
        )
    package = __import__("importlib").import_module(ROOT.name)
    package.register()
    try:
        bpy.ops.wm.open_mainfile(
            filepath=str(fixture / "source.blend"), load_ui=False, use_scripts=False
        )
        mesh = bpy.data.objects["MeshvennScan"]
        rig = bpy.data.objects["MeshvennCanonicalRig"]
        expected = source_snapshot(mesh, rig)
        settings = bpy.context.scene.bpt_settings
        settings.export_modular_character = True
        settings.export_modular_manifest_path = str(fixture / "authoring.json")
        settings.export_output_path = str(out / "reexport.glb")
        settings.export_overwrite_existing = False
        if bpy.ops.bpt.export_existing_modular_source() != {"FINISHED"}:
            raise ValueError("No Rebuild failed")
        if source_snapshot(mesh, rig) != expected:
            raise ValueError("No Rebuild changed authored source")
    finally:
        package.unregister()
    image = material_signature(reference / "character.glb")
    if image != material_signature(
        fixture / "character.glb"
    ) or image != material_signature(out / "reexport.glb"):
        raise ValueError("Image bytes or PBR semantics changed")
    _, values, evidence = glb_surfaces(fixture / "character.glb")
    failures = {
        k: v
        for k, v in values.items()
        if (v > LIMITS[k][1] if LIMITS[k][0] == "max" else v < LIMITS[k][1])
    }
    reader = api("implementations.glb_export.modular_gltf")
    g, _ = reader.read_glb(fixture / "character.glb")
    count = sum(
        g["accessors"][p["indices"]]["count"] // 3
        for m in g["meshes"]
        for p in m["primitives"]
    )
    structural = (
        len(g["meshes"]) == 5
        and len(g["skins"]) == 1
        and len(g["skins"][0]["joints"]) == 18
        and len(new_spec.sockets) == 8
        and count <= 18000
        and not g.get("animations")
    )
    report = dict(
        schema_version=1,
        asset_sha256=manifest["sha256"],
        reference_sha256=asset_sha,
        policy=policy,
        protected_vertex_count=len(protected),
        protected_vertex_error_m=protected_error,
        front_projection_error_m=front_error,
        intentional_arm_depth_change_max_m=move,
        protected_authority_changes=changes,
        original_surface=original_surface,
        candidate_surface=current_surface,
        weights_uv_material_pixels_rig_unchanged=True,
        images_pbr_unchanged=True,
        no_rebuild_passed=True,
        native_profile=values,
        failed_native_checks=failures,
        native_evidence=evidence,
        structural_contract_passed=structural,
        passed=not failures and structural,
        visual_acceptance=False,
        consumer_admission=False,
        scope="New source shape qualification, never unchanged-source LOD fidelity or consumer admission",
    )
    if roundness is not None:
        report["roundness"] = roundness
    if loft:
        report["intentional_arm_volume_change_max_m"] = report.pop(
            "intentional_arm_depth_change_max_m"
        )
        report["front_profile_change_intentional"] = True
    write_json(out / "qualification.json", report)
    if source.digest(fixture / "source.blend") != manifest["editable_source_sha256"]:
        raise ValueError("Frozen source file changed")
    if not report["passed"]:
        raise ValueError("Authored arm source failed qualification")
    print(
        "Authored arm source PASS: exact protected geometry/weights/UV/images/rest rig; No Rebuild and native GLB profile"
    )


if __name__ == "__main__":
    main()
