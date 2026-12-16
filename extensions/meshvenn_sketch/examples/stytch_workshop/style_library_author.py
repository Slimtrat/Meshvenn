"""Assemble an interchangeable ten-module library on the unchanged latest native rig."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys

import bpy

HERE = Path(__file__).resolve().parent
ROOT = next(
    (
        p
        for p in HERE.parents
        if (p / "extensions/meshvenn_sketch").is_dir() and (p / "example/v2").is_dir()
    ),
    None,
)
sys.path.insert(0, str(HERE))
import author
import glb
from character_set_author import (
    add_native_collar,
    export_selection,
    module_geometry,
    weld_import_seams,
    save,
    TARGET_SHA,
)

PACK_ID = "stytch-patchwork-library-v1"
INPUTS = (
    "StytchCelestialHeadV1",
    "StytchCelestialLegV1",
    "StytchForgeArmV1",
    "StytchForgeLegV1",
    "StytchCrystalArmV1",
    "StytchCrystalLegV1",
)
EXPECTED = {
    "celestial-head-imagegen-v1": ("head", "celestial-v1"),
    "celestial-leg-l-v1": ("left-leg", "celestial-v1"),
    "forge-arm-r-imagegen-v1": ("right-arm", "forge-v1"),
    "forge-boot-l-imagegen-v1": ("left-leg", "forge-v1"),
    "amethyst-arm-l-v1": ("left-arm", "amethyst-v1"),
    "amethyst-leg-r-v1": ("right-leg", "amethyst-v1"),
}
BASE_IDS = {
    "artisan-head-imagegen-v1",
    "harvest-arm-imagegen-v1",
    "trail-boot-l-imagegen-v1",
    "anchor-sabot-r-imagegen-v1",
}
REGIONS = {"head", "left-arm", "right-arm", "left-leg", "right-leg"}


def definitions():
    return [
        dict(set_id=id, label=label, module_ids=members, gameplay_bonus=None)
        for id, label, members in (
            (
                "artisan-v1",
                "Artisan",
                ["artisan-head-imagegen-v1", "harvest-arm-imagegen-v1"],
            ),
            (
                "nomad-v1",
                "Nomade",
                ["trail-boot-l-imagegen-v1", "anchor-sabot-r-imagegen-v1"],
            ),
            (
                "celestial-v1",
                "Celeste",
                ["celestial-head-imagegen-v1", "celestial-leg-l-v1"],
            ),
            (
                "forge-v1",
                "Forge",
                ["forge-arm-r-imagegen-v1", "forge-boot-l-imagegen-v1"],
            ),
            ("amethyst-v1", "Amethyste", ["amethyst-arm-l-v1", "amethyst-leg-r-v1"]),
        )
    ]


def presets():
    return [
        dict(id=id, label=label, module_ids=ids)
        for id, label, ids in (
            (
                "artisan-baseline",
                "Atelier : les quatre pieces de depart",
                [
                    "artisan-head-imagegen-v1",
                    "harvest-arm-imagegen-v1",
                    "trail-boot-l-imagegen-v1",
                    "anchor-sabot-r-imagegen-v1",
                ],
            ),
            (
                "celestial-duo",
                "Duo Celeste",
                ["celestial-head-imagegen-v1", "celestial-leg-l-v1"],
            ),
            (
                "forge-duo",
                "Duo Forge",
                ["forge-arm-r-imagegen-v1", "forge-boot-l-imagegen-v1"],
            ),
            (
                "amethyst-duo",
                "Duo Amethyste",
                ["amethyst-arm-l-v1", "amethyst-leg-r-v1"],
            ),
            (
                "patchwork-five-regions",
                "Patchwork : cinq regions combinees",
                [
                    "celestial-head-imagegen-v1",
                    "amethyst-arm-l-v1",
                    "forge-arm-r-imagegen-v1",
                    "forge-boot-l-imagegen-v1",
                    "amethyst-leg-r-v1",
                ],
            ),
        )
    ]


def validate_choices(modules, sets, choices):
    by_id = {m["id"]: m for m in modules}
    if len(modules) != 10 or len(by_id) != 10:
        raise ValueError("Exactly ten unique library modules required")
    if set(by_id) != BASE_IDS | set(EXPECTED):
        raise ValueError("Changed ten-module catalogue")
    used = []
    for group in sets:
        members = group["module_ids"]
        if (
            len(members) != 2
            or len(set(members)) != 2
            or group["gameplay_bonus"] is not None
        ):
            raise ValueError(
                "Each style set requires two members and no inferred gameplay bonus"
            )
        if len({by_id[id]["replaces_region"] for id in members}) != 2:
            raise ValueError("A duo must use two distinct anatomical regions")
        used.extend(members)
    if len(used) != 10 or set(used) != set(by_id):
        raise ValueError("Each module belongs to exactly one style duo")
    for choice in choices:
        ids = choice["module_ids"]
        if len(ids) != len(set(ids)) or not set(ids) <= set(by_id):
            raise ValueError("Unknown or repeated preset module")
        regions = [by_id[id]["replaces_region"] for id in ids]
        if len(regions) != len(set(regions)) or not set(regions) <= REGIONS:
            raise ValueError("A preset cannot equip two replacements on one region")


def run(base, inputs, output):
    if output.exists():
        raise FileExistsError("Choose a fresh style library output")
    baseline = json.loads((base / "pack.json").read_bytes())
    if (
        baseline["pack_id"] != "stytch-imagegen-character-set-v1"
        or baseline["target"]["character_sha256"] != TARGET_SHA
    ):
        raise ValueError("Unexpected immutable library baseline")
    if {m["id"] for m in baseline["modules"]} != BASE_IDS:
        raise ValueError("Base modules changed")
    if glb.digest(base / "source.blend") != baseline["editable_source"]["sha256"]:
        raise ValueError("Base editable source changed")
    incoming = []
    seen = set(BASE_IDS)
    for folder in inputs:
        pack = json.loads((folder / "pack.json").read_bytes())
        if pack["target"]["character_sha256"] != TARGET_SHA:
            raise ValueError("Foreign module target")
        for module in pack["modules"]:
            id = module["id"]
            if id in seen or id not in EXPECTED:
                raise ValueError("Duplicate or unknown new module identity")
            seen.add(id)
            if module["replaces_region"] != EXPECTED[id][0]:
                raise ValueError("Module anatomical region changed")
            path = folder / module["skinned"]["file"]
            if glb.digest(path) != module["skinned"]["sha256"]:
                raise ValueError("Input module bytes changed")
            doc, binary = glb.read(path)
            glb.check_rig(doc, binary, baseline["target"]["joint_profile"])
            incoming.append((folder, pack, module, path))
    if seen != BASE_IDS | set(EXPECTED):
        raise ValueError("All six new duo modules are required")
    bpy.ops.wm.open_mainfile(filepath=str(base / "source.blend"), use_scripts=False)
    source = bpy.data.objects["MeshvennScan"]
    rig = source.find_armature()
    snapshot = author.source_snapshot(source, rig)
    if snapshot != baseline["target"]["source_snapshot_sha256"]:
        raise ValueError("Base native source snapshot changed")
    objects = {
        json.loads(o["meshvenn_workshop_module"])["id"]: o
        for o in bpy.context.scene.objects
        if "meshvenn_workshop_module" in o
    }
    if set(objects) != BASE_IDS:
        raise ValueError("Unexpected objects in base authored source")
    spec = json.loads(
        (ROOT / "example/v2/modular/StytchDummyClothJoints/authoring.json").read_bytes()
    )
    output.mkdir(parents=True)
    (output / "skinned").mkdir()
    (output / "attachments").mkdir()
    target = deepcopy(baseline["target"])
    reference = target["assembly_reference"]
    if (
        glb.digest(base / reference["file"]) != reference["sha256"]
        or glb.digest(base / "reference-partition.json")
        != reference["partition_sha256"]
    ):
        raise ValueError("Base preview reference or partition changed")
    shutil.copyfile(base / reference["file"], output / reference["file"])
    shutil.copyfile(
        base / "reference-partition.json", output / "reference-partition.json"
    )
    # Base geometry and image identities remain unchanged. No old runtime proof
    # is transplanted: all ten native scenes are compiled by the fresh intake.
    if (base / "textures").is_dir():
        shutil.copytree(base / "textures", output / "textures")
    records = []
    source_modules = []
    for original in baseline["modules"]:
        module = deepcopy(original)
        module.pop("runtime_scene", None)
        path = base / module["skinned"]["file"]
        if glb.digest(path) != module["skinned"]["sha256"]:
            raise ValueError("Immutable base GLB changed")
        shutil.copyfile(path, output / module["skinned"]["file"])
        records.append(module)
        source_modules.append(
            dict(
                id=module["id"],
                source_pack_id=baseline["pack_id"],
                source_pack_sha256=glb.digest(base / "pack.json"),
                input_glb_sha256=module["skinned"]["sha256"],
                output_glb_sha256=module["skinned"]["sha256"],
                route="byte-preserved-base",
            )
        )
    for folder, pack, original, path in incoming:
        before = set(bpy.context.scene.objects)
        bpy.ops.import_scene.gltf(filepath=str(path), disable_bone_shape=True)
        added = set(bpy.context.scene.objects) - before
        meshes = [o for o in added if o.type == "MESH"]
        if len(meshes) != 1:
            raise ValueError("One imported mesh required")
        obj = meshes[0]
        matrix = source.matrix_world.inverted() @ obj.matrix_world
        obj.parent = None
        obj.data.transform(matrix)
        obj.matrix_world = source.matrix_world.copy()
        for modifier in obj.modifiers:
            if modifier.type != "ARMATURE":
                raise ValueError("Unexpected incoming modifier")
            modifier.object = rig
        for extra in added - {obj}:
            bpy.data.objects.remove(extra, do_unlink=True)
        obj.name = original["id"]
        weld = weld_import_seams(obj)
        module = {
            k: deepcopy(v)
            for k, v in original.items()
            if k not in ("skinned", "runtime_scene", "geometry", "appearance")
        }
        module["set_id"] = EXPECTED[module["id"]][1]
        module["gameplay_stats"] = None
        module["import_seam_restore"] = weld
        module["source_module"] = dict(
            pack_id=pack["pack_id"], glb_sha256=original["skinned"]["sha256"]
        )
        if module["replaces_region"] == "head":
            module["reference_seam"] = add_native_collar(obj, source, spec)
            module["native_chain"] = ["spine", "chest", "neck", "head"]
        obj["meshvenn_workshop_module"] = json.dumps(module, sort_keys=True)
        out = output / "skinned" / (module["id"] + ".glb")
        author.export_module(obj, rig, out)
        doc, binary = glb.read(out)
        glb.check_rig(doc, binary, target["joint_profile"])
        if len(doc["meshes"]) != 1 or len(doc["skins"]) != 1 or doc.get("animations"):
            raise ValueError("Invalid library module export")
        glb.module_metadata(
            out,
            {
                **module,
                "contract": "meshvenn.sketch.module-asset",
                "version": 1,
                "target_character_sha256": TARGET_SHA,
            },
        )
        positive = {
            obj.vertex_groups[g.group].name
            for v in obj.data.vertices
            for g in v.groups
            if g.weight > 0
        }
        records.append(
            {
                **module,
                "skinned": dict(
                    file=out.relative_to(output).as_posix(),
                    sha256=glb.digest(out),
                    binding="reuse-native-skin-by-name",
                    deform_bones=sorted(positive),
                ),
                "geometry": module_geometry(obj),
            }
        )
        objects[module["id"]] = obj
        source_modules.append(
            dict(
                id=module["id"],
                source_pack_id=pack["pack_id"],
                source_pack_sha256=glb.digest(folder / "pack.json"),
                input_glb_sha256=original["skinned"]["sha256"],
                output_glb_sha256=glb.digest(out),
                route="import-rebind-weld"
                + (
                    "-exact-native-collar"
                    if module["replaces_region"] == "head"
                    else ""
                ),
            )
        )
    groups = definitions()
    choices = presets()
    validate_choices(records, groups, choices)
    principal = "patchwork-five-regions"
    chosen = next(c["module_ids"] for c in choices if c["id"] == principal)
    selected = {id for id in chosen}
    by_id = {m["id"]: m for m in records}
    replaced = {by_id[id]["replaces_region"] for id in selected}
    for id, obj in objects.items():
        obj.hide_set(id not in selected)
        obj.hide_render = id not in selected
    for region, name in target["region_nodes"].items():
        bpy.data.objects[name].hide_set(region in replaced)
        bpy.data.objects[name].hide_render = region in replaced
    source.hide_set(True)
    source.hide_render = True
    if author.source_snapshot(source, rig) != snapshot:
        raise ValueError("Original native source was changed")
    if len([o for o in bpy.context.scene.objects if o.type == "ARMATURE"]) != 1:
        raise ValueError("Imported skeletons survived library assembly")
    bpy.ops.wm.save_as_mainfile(filepath=str(output / "source.blend"), compress=True)
    visible = [
        bpy.data.objects[n]
        for r, n in target["region_nodes"].items()
        if r not in replaced
    ] + [objects[id] for id in chosen]
    export_selection(visible, rig, output / "hero-character.glb")
    manifest = dict(
        contract="meshvenn.sketch.module-pack",
        version=1,
        pack_id=PACK_ID,
        target=target,
        modules=records,
        authoring_mode="immutable-base-plus-six-image-derived-native-rig-modules",
        verification_status="unknown",
        editable_source=dict(
            file="source.blend", sha256=glb.digest(output / "source.blend")
        ),
        assembled_character=dict(
            file="hero-character.glb",
            sha256=glb.digest(output / "hero-character.glb"),
            preset_id=principal,
            consumer_admission=False,
        ),
        assembly_demo=True,
        style_sets=groups,
        presets=choices,
        default_preset=principal,
        assembly_rules=dict(
            maximum_replacements_per_region=1,
            simultaneous_catalogue_loadout=False,
            gameplay_bonus=None,
        ),
        source_modules=source_modules,
    )
    save(output / "pack.json", manifest)
    print(
        "STYLE LIBRARY AUTHOR PASS: ten modules on one unchanged rig; five two-member style sets; five exclusive-region presets; only one hero GLB"
    )


def reexport(from_blend, output):
    """Export the actual saved library meshes without source checkout or DLL."""
    if output.exists():
        raise FileExistsError("Choose a fresh saved-library output")
    previous = json.loads((from_blend.parent / "pack.json").read_bytes())
    if (
        previous["pack_id"] != PACK_ID
        or previous["target"]["character_sha256"] != TARGET_SHA
    ):
        raise ValueError("Foreign saved style library")
    validate_choices(previous["modules"], previous["style_sets"], previous["presets"])
    bpy.ops.wm.open_mainfile(filepath=str(from_blend), use_scripts=False)
    source = bpy.data.objects["MeshvennScan"]
    rig = source.find_armature()
    snapshot = author.source_snapshot(source, rig)
    if snapshot != previous["target"]["source_snapshot_sha256"]:
        raise ValueError("Original native body, weights or rig were edited")
    models = {
        json.loads(o["meshvenn_workshop_module"])["id"]: o
        for o in bpy.context.scene.objects
        if "meshvenn_workshop_module" in o
    }
    if set(models) != {m["id"] for m in previous["modules"]}:
        raise ValueError("Saved module identities changed")
    output.mkdir(parents=True)
    (output / "skinned").mkdir()
    (output / "attachments").mkdir()
    reference = previous["target"]["assembly_reference"]
    if (
        glb.digest(from_blend.parent / reference["file"]) != reference["sha256"]
        or glb.digest(from_blend.parent / "reference-partition.json")
        != reference["partition_sha256"]
    ):
        raise ValueError("Saved derived native reference changed")
    shutil.copyfile(from_blend.parent / reference["file"], output / reference["file"])
    shutil.copyfile(
        from_blend.parent / "reference-partition.json",
        output / "reference-partition.json",
    )
    for module in previous["modules"]:
        obj = models[module["id"]]
        path = output / module["skinned"]["file"]
        author.export_module(obj, rig, path)
        doc, binary = glb.read(path)
        glb.check_rig(doc, binary, previous["target"]["joint_profile"])
        metadata = {
            k: deepcopy(v)
            for k, v in module.items()
            if k not in ("skinned", "runtime_scene", "appearance", "geometry")
        }
        glb.module_metadata(
            path,
            {
                **metadata,
                "contract": "meshvenn.sketch.module-asset",
                "version": 1,
                "target_character_sha256": TARGET_SHA,
            },
        )
        module["skinned"]["sha256"] = glb.digest(path)
        module["skinned"]["deform_bones"] = sorted(
            {
                obj.vertex_groups[g.group].name
                for v in obj.data.vertices
                for g in v.groups
                if g.weight > 0
            }
        )
        module["geometry"] = module_geometry(obj)
        module.pop("runtime_scene", None)
        module.pop("appearance", None)
    principal = previous["default_preset"]
    chosen = next(c["module_ids"] for c in previous["presets"] if c["id"] == principal)
    by_id = {m["id"]: m for m in previous["modules"]}
    selected = set(chosen)
    replaced = {by_id[id]["replaces_region"] for id in chosen}
    if len(replaced) != len(chosen):
        raise ValueError("Preset has conflicting replacements")
    for id, obj in models.items():
        obj.hide_set(id not in selected)
        obj.hide_render = id not in selected
    for region, name in previous["target"]["region_nodes"].items():
        bpy.data.objects[name].hide_set(region in replaced)
        bpy.data.objects[name].hide_render = region in replaced
    source.hide_set(True)
    source.hide_render = True
    if author.source_snapshot(source, rig) != snapshot:
        raise ValueError("Reexport changed native source")
    bpy.ops.wm.save_as_mainfile(filepath=str(output / "source.blend"), compress=True)
    visible = [
        bpy.data.objects[n]
        for r, n in previous["target"]["region_nodes"].items()
        if r not in replaced
    ] + [models[id] for id in chosen]
    export_selection(visible, rig, output / "hero-character.glb")
    previous["editable_source"]["sha256"] = glb.digest(output / "source.blend")
    previous["assembled_character"]["sha256"] = glb.digest(
        output / "hero-character.glb"
    )
    previous["authoring_mode"] = "saved-mesh-reexport"
    previous["verification_status"] = "unknown"
    previous["saved_mesh_edits_require_requalification"] = True
    for row in previous.get("source_modules", []):
        row["output_glb_sha256"] = by_id[row["id"]]["skinned"]["sha256"]
        row["route"] = "saved-mesh-reexport"
    save(output / "pack.json", previous)
    print(
        "STYLE LIBRARY REEXPORT PASS: ten actual saved meshes, one preset hero; fresh source/texture/native receipts required"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--base",
        type=Path,
        default=(
            ROOT / "example/v2/modules/StytchImagegenCharacterSetV1" if ROOT else None
        ),
    )
    p.add_argument("--input-pack", type=Path, action="append")
    p.add_argument("--from-blend", type=Path)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    if a.from_blend:
        if a.input_pack:
            p.error("Choose frozen input packs OR saved Blender source")
        reexport(a.from_blend.resolve(), a.output.resolve())
    else:
        if ROOT is None or a.base is None:
            p.error(
                "Fresh reassembly needs checkout; use --from-blend for portable editing"
            )
        inputs = a.input_pack or [ROOT / "example/v2/modules" / n for n in INPUTS]
        run(a.base.resolve(), [p.resolve() for p in inputs], a.output.resolve())
