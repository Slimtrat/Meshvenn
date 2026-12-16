"""Fail-closed portable qualification for whole native-region replacements."""

import json
from pathlib import Path
from body_catalog import definitions, PACK_ID
from gameplay_delivery import checked_file, document, require, TARGET_SHA


def verify(root):
    root = Path(root)
    pack = json.loads((root / "pack.json").read_bytes())
    body3 = pack.get("pack_id") == "stytch-body-v3"
    target_sha = TARGET_SHA
    selected_definitions = definitions
    if body3:
        from body_v3_catalog import (
            definitions as selected_definitions,
            TARGET_SHA as target_sha,
        )

    require(
        pack["contract"] == "meshvenn.sketch.module-pack"
        and pack["version"] == 1
        and pack["pack_id"] in (PACK_ID, "stytch-body-v3"),
        "Unsupported replacement pack",
    )
    require(pack["target"]["character_sha256"] == target_sha, "Foreign body reference")
    require(
        pack["editable_source"]["file"] == "source.blend", "Invalid editable source"
    )
    checked_file(root, pack["editable_source"])
    expected = {d["id"]: d for d in selected_definitions()}
    modules = {m["id"]: m for m in pack["modules"]}
    require(
        len(pack["modules"]) == 4 and set(modules) == set(expected),
        "Incomplete or duplicate limbs",
    )
    native = json.loads((root / "godot-validation.json").read_bytes())
    blender = json.loads((root / "validation.json").read_bytes())
    visibility = json.loads((root / "visibility.json").read_bytes())
    require(
        visibility["passed"]
        and not visibility.get("synthetic_hidden_control")
        and visibility["replaced_regions_hidden"]
        and visibility["source_sha256"] == pack["editable_source"]["sha256"]
        and visibility["min_best_visible_fraction"] == 0.60,
        "Failed or stale replacement visibility",
    )
    visible = {v["id"]: v for v in visibility["modules"]}
    require(set(visible) == set(expected), "Incomplete replacement visibility")
    require(
        blender["source_preserved"]
        and blender["editable_source_sha256"] == pack["editable_source"]["sha256"]
        and blender["target_character_sha256"]
        == native["target_character_sha256"]
        == target_sha,
        "Stale source/native proof",
    )
    require(
        (
            native["skinned_modules"],
            native["static_attachments"],
            native["native_skeletons"],
            native["owner_presence_checks"],
        )
        == (4, 0, 1, 64),
        "Wrong native replacement coverage",
    )
    require(
        native["source_free_pck"]
        and not native["source_glbs_available"]
        and native["runtime_modules"] == 4
        and native["runtime_owner_presence_checks"] == 64
        and native["runtime_rigid_attachments"] == 0,
        "Missing source-free articulated delivery",
    )
    require(
        native["runtime_cache_rejections"] == 9
        and all(
            native[k]
            for k in (
                "native_rests_preserved",
                "runtime_native_rests_preserved",
                "stale_import_rejected",
                "tampered_import_rejected",
                "runtime_failure_exit_verified",
            )
        ),
        "Missing negative/runtime controls",
    )
    for key in ("body_assembly", "runtime_body_assembly"):
        a = native[key]
        require(
            a["ok"]
            and a["mask_checks"] == 64
            and a["install_remove_cycles"] >= 5
            and a["negative_actions"] >= 5
            and a["original_state_preserved"],
            "Missing real install/remove/state proof",
        )
    proofs = {p["id"]: p for p in blender["modules"]}
    require(set(proofs) == set(expected), "Incomplete articulated source proof")
    for id, module in modules.items():
        require(
            all(module.get(k) == v for k, v in expected[id].items()),
            "Changed native region/chain declaration",
        )
        require(
            "attachment" not in module and "runtime_attachment_scene" not in module,
            "Whole limbs must not use a rigid mount",
        )
        hashes = {}
        for kind, prefix, extension in (
            ("skinned", "skinned", "glb"),
            ("runtime_scene", "runtime", "scn"),
        ):
            record = module[kind]
            require(
                record["file"] == f"{prefix}/{id}.{extension}",
                "Invalid limb asset route",
            )
            data = checked_file(root, record)
            hashes[kind] = record["sha256"]
            if kind == "skinned":
                d = document(data)
                require(
                    len(d["meshes"]) == len(d["skins"]) == 1
                    and len(d["skins"][0]["joints"]) == 18
                    and not d.get("animations"),
                    "Unexpected rig/body in limb",
                )
                require(
                    d["asset"]["extras"]["meshvenn_module_asset"]["replaces_region"]
                    == module["replaces_region"],
                    "Wrong embedded replacement region",
                )
                require(
                    set(record["deform_bones"]) == set(module["native_chain"]),
                    "Incomplete articulated chain",
                )
            else:
                require(
                    record["source_sha256"] == module["skinned"]["sha256"],
                    "Stale runtime limb",
                )
        require(native["module_artifacts"][id] == hashes, "Stale per-limb native proof")
        p = proofs[id]
        require(
            p["pose_probes"] == 12
            and p["triangles"]
            == module["geometry"]["triangles"]
            <= (12000 if body3 else 6000)
            and max(p["max_source_raw_error_m"], p["reimport_error_m"]) < 1e-5,
            "Failed articulated source fidelity",
        )
        v = visible[id]
        require(
            v["sha256"] == module["skinned"]["sha256"]
            and v["passed"]
            and len(v["views"]) == 6
            and v["best_visible_fraction"] >= 0.60,
            "Hidden or stale replacement",
        )
        require(
            module["geometry"]["mass_kg"] is None
            and module["geometry"]["collision_shape"] is None,
            "Unqualified physics claim",
        )
    require(
        sum(m["geometry"]["triangles"] for m in modules.values())
        < (40000 if body3 else 25000),
        "Limb triangle budget exceeded",
    )
    if body3:
        from body_v3_catalog import SOURCE_SHA

        require(
            pack["target"]["source_sha256"] == SOURCE_SHA, "Foreign latest dummy source"
        )
        require(
            pack["target"]["region_nodes"]
            == {
                r: "Cloth_" + r.replace("-", "_")
                for r in ("body-core", "left-arm", "right-arm", "left-leg", "right-leg")
            },
            "Changed latest dummy region identities",
        )
        generation = json.loads(checked_file(root, pack["engine_generation"]))
        require(
            generation["source_sha256"] == pack["editable_source"]["sha256"]
            and generation["target_character_sha256"] == target_sha,
            "Stale engine source binding",
        )
        calls = generation["calls"]
        labels = set()
        for id in expected:
            parts = ["upper", "lower"]
            parts += (
                ["palm", "finger-1", "finger1"]
                if "salvage-arm" in id
                else ["palm", "drum"] if "impact-arm" in id else ["boot", "sole"]
            )
            labels.update(id + "/" + part for part in parts)
        require(
            {c["label"] for c in calls} == labels, "Foreign or missing drawn profile"
        )
        require(
            len(calls) == 17 and len({c["label"] for c in calls}) == 17,
            "Incomplete native engine extraction",
        )
        require(
            all(
                c["action"] == "geometry.mesh"
                and c["provenance"]["native_abi"] == 1
                and c["provenance"]["mesh_mode"] == "surface-nets"
                and c["provenance"]["isolation"] == "subprocess"
                and c["polish_max_movement_normalized"] <= 1.5 / c["resolution"]
                for c in calls
            ),
            "Invalid native engine provenance or host polish",
        )
        style = json.loads((root / "style-validation.json").read_bytes())
        require(
            style["passed"]
            and not style["synthetic_control"]
            and style["source_sha256"] == pack["editable_source"]["sha256"]
            and style["attachment_tolerance_m"] == 0.003,
            "Failed or stale visible attachment proof",
        )
        styles = {m["id"]: m for m in style["modules"]}
        require(
            set(styles) == set(expected)
            and all(
                v["passed"]
                and v["attached_components"] == v["components"]
                and v["sha256"] == modules[id]["skinned"]["sha256"]
                for id, v in styles.items()
            ),
            "Detached V3 part or stale component proof",
        )
    return pack
