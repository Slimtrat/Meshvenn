"""Fail-closed identity and producer-evidence gate for the image-derived arm."""

import hashlib
import json
from pathlib import Path
from gameplay_delivery import checked_file, document, require

TARGET_SHA = "47bcd4a8d9965584d8fca38399a2e680b6277522061c5dce7f11743b991757f0"
PACK_ID = "stytch-imagegen-harvest-v1"


def verify(folder):
    root = Path(folder)

    def read(name):
        return json.loads((root / name).read_bytes())

    pack = read("pack.json")
    require(
        pack["contract"] == "meshvenn.sketch.module-pack"
        and pack["version"] == 1
        and pack["pack_id"] == PACK_ID,
        "Foreign module pack",
    )
    require(
        pack["target"]["character_sha256"] == TARGET_SHA
        and pack["verification_status"] == "unknown",
        "Changed target or unsupported acceptance claim",
    )
    require(
        pack["target"]["coordinates"]["normalization"]["scale"] == 1
        and not pack["target"]["coordinates"]["normalization"]["normalized_height"],
        "Second normalization",
    )
    require(
        pack["editable_source"]["file"] == "source.blend",
        "Foreign editable source path",
    )
    checked_file(root, pack["editable_source"])
    require(
        len(pack["modules"]) == 1, "Incomplete or duplicate image-derived catalogue"
    )
    module = pack["modules"][0]
    require(
        module["id"] == "harvest-arm-imagegen-v1"
        and module["category"] == "replacement"
        and module["owner_region"] == module["replaces_region"] == "left-arm"
        and module["native_chain"] == ["upper_arm.L", "forearm.L", "hand.L"],
        "Wrong replacement or chain",
    )
    require(
        module["socket_id"] is None and "attachment" not in module,
        "Complete limb cannot use a rigid mount",
    )
    hashes = {}
    for key, prefix, ext in (
        ("skinned", "skinned", "glb"),
        ("runtime_scene", "runtime", "scn"),
    ):
        record = module[key]
        require(
            record["file"] == f"{prefix}/{module['id']}.{ext}", "Wrong module route"
        )
        data = checked_file(root, record)
        hashes[key] = record["sha256"]
        if key == "skinned":
            doc = document(data)
            require(
                len(doc["meshes"]) == len(doc["skins"]) == 1
                and len(doc["skins"][0]["joints"]) == 18
                and not doc.get("animations"),
                "Unexpected body or rig",
            )
            require(
                doc["asset"]["extras"]["meshvenn_module_asset"]["replaces_region"]
                == "left-arm",
                "Wrong embedded region",
            )
        else:
            require(
                record["source_sha256"] == module["skinned"]["sha256"],
                "Stale compiled scene",
            )
    geometry = module["geometry"]
    require(
        geometry["triangles"] < 30000
        and geometry["mass_kg"] is None
        and geometry["collision_shape"] is None,
        "Unsupported budget/physics",
    )
    recipe, generation = read("recipe.json"), read("generation.json")
    require(
        recipe["camera_verified"] is False
        and generation["verification_status"] == "unknown"
        and all(v["camera_verified"] is False for v in generation["views"]),
        "Generated cameras were certified",
    )
    require(
        recipe["inputs"] == generation["inputs"]
        and set(recipe["inputs"]) == {"concept-sheet-v1.png", "oblique-v1.png"},
        "Changed image input identities",
    )
    for name, sha in recipe["inputs"].items():
        require(
            hashlib.sha256((root / "inputs" / name).read_bytes()).hexdigest() == sha,
            "Input image changed",
        )
    require(
        len(generation["parts"]) == 5
        and [p["source_region"] for p in generation["parts"]]
        == ["whole", "whole", "whole", "upper-finger", "lower-finger"],
        "Missing two-finger correspondence",
    )
    require(
        all(
            p["backend_state"] == "complete"
            and p["action"] == "geometry.mesh"
            and p["verification_status"] == "unknown"
            for p in generation["parts"]
        ),
        "Missing actual native reconstruction",
    )
    for i, part in enumerate(generation["parts"]):
        for name, sha in part["mask_sha256"].items():
            require(
                hashlib.sha256(
                    (root / "reconstruction-masks" / f"{i}-{name}.png").read_bytes()
                ).hexdigest()
                == sha,
                "Changed source-region silhouette",
            )
    require(
        module["appearance"]["albedo"] == generation["atlas"], "Stale texture identity"
    )
    checked_file(root, generation["atlas"])
    native, blender = read("godot-validation.json"), read("validation.json")
    require(
        native["target_character_sha256"]
        == blender["target_character_sha256"]
        == TARGET_SHA
        and native["module_artifacts"][module["id"]] == hashes,
        "Stale native receipts",
    )
    require(
        blender["source_preserved"]
        and blender["editable_source_sha256"] == pack["editable_source"]["sha256"],
        "Changed source receipt",
    )
    probe = blender["modules"][0]
    require(
        probe["id"] == module["id"]
        and probe["triangles"] == geometry["triangles"]
        and probe["pose_probes"] == 12
        and max(probe["max_source_raw_error_m"], probe["reimport_error_m"]) < 1e-5,
        "Failed deform/export fidelity",
    )
    require(
        native["skinned_modules"]
        == native["native_skeletons"]
        == native["runtime_modules"]
        == 1
        and native["static_attachments"] == 0
        and native["owner_presence_checks"]
        == native["runtime_owner_presence_checks"]
        == 16,
        "Incomplete native module coverage",
    )
    for key in (
        "source_free_pck",
        "native_rests_preserved",
        "runtime_native_rests_preserved",
        "module_texture_pixels_preserved",
        "runtime_texture_pixels_preserved",
        "runtime_texture_negative_verified",
        "stale_import_rejected",
        "tampered_import_rejected",
        "runtime_failure_exit_verified",
    ):
        require(native[key] is True, "Missing producer gate: " + key)
    require(
        native["source_glbs_available"] is False
        and native["runtime_cache_rejections"] == 9,
        "Missing source-free negatives",
    )
    for key in ("body_assembly", "runtime_body_assembly"):
        proof = native[key]
        require(
            proof["ok"]
            and proof["mask_checks"] == 16
            and proof["install_remove_cycles"] == 2
            and proof["negative_actions"] == 8
            and proof["original_state_preserved"],
            "Missing reversible replacement proof",
        )
    for name, kind in (
        ("style-validation.json", "attachment"),
        ("visibility.json", "visibility"),
    ):
        evidence = read(name)
        require(
            evidence["passed"]
            and evidence["source_sha256"] == pack["editable_source"]["sha256"],
            "Failed/stale " + kind,
        )
        proof = evidence["modules"][0]
        require(
            proof["sha256"] == module["skinned"]["sha256"] and proof["passed"],
            "Stale geometry proof",
        )
        if kind == "attachment":
            require(
                not evidence["synthetic_control"]
                and proof["components"] == proof["attached_components"] == 5,
                "Detached image-derived part",
            )
        else:
            require(
                not evidence["synthetic_hidden_control"]
                and evidence["replaced_regions_hidden"]
                and proof["best_visible_fraction"] >= 0.6,
                "Hidden replacement",
            )
    return pack
