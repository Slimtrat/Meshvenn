"""Portable, fail-closed checks for the eight-piece producer delivery."""

import hashlib
import json
import math
from pathlib import Path
import struct
from gameplay_catalog import definitions, PACK_ID

TARGET_SHA = "58bb85ca53f4bc437b7eb62777ea2d25aeb84aee7b46c4a53f837a507f89849b"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def checked_file(root, record):
    name = record["file"]
    require(isinstance(name, str) and "\\" not in name, "Invalid asset path")
    path = (root / name).resolve()
    require(path.is_relative_to(root.resolve()), "Asset path escapes delivery")
    data = path.read_bytes()
    require(
        hashlib.sha256(data).hexdigest() == record["sha256"],
        "Asset fingerprint changed: " + name,
    )
    return data


def document(data):
    require(
        len(data) >= 20
        and struct.unpack_from("<4sII", data) == (b"glTF", 2, len(data)),
        "Invalid GLB header",
    )
    size, kind = struct.unpack_from("<II", data, 12)
    require(kind == 0x4E4F534A, "Missing GLB JSON")
    return json.loads(data[20 : 20 + size])


def verify(root):
    root = Path(root)
    pack = json.loads((root / "pack.json").read_text("utf-8"))
    require(
        pack["contract"] == "meshvenn.sketch.module-pack"
        and pack["version"] == 1
        and pack["pack_id"] == PACK_ID,
        "Unsupported module catalog",
    )
    require(
        pack["target"]["character_sha256"] == TARGET_SHA, "Foreign target character"
    )
    expected = {d["id"]: d for d in definitions()}
    modules = {m["id"]: m for m in pack["modules"]}
    require(
        len(pack["modules"]) == 8 and set(modules) == set(expected),
        "Incomplete or duplicate utility modules",
    )
    require(
        pack["editable_source"]["file"] == "source.blend", "Wrong editable-source route"
    )
    checked_file(root, pack["editable_source"])
    native = json.loads((root / "godot-validation.json").read_text("utf-8"))
    blender = json.loads((root / "validation.json").read_text("utf-8"))
    visibility = json.loads((root / "visibility.json").read_text("utf-8"))
    require(
        not visibility.get("synthetic_hidden_control", False)
        and visibility["source_sha256"] == pack["editable_source"]["sha256"]
        and visibility["min_best_visible_fraction"] == 0.60
        and visibility["passed"],
        "Stale or failed visibility proof",
    )
    visible = {r["id"]: r for r in visibility["modules"]}
    require(set(visible) == set(expected), "Incomplete visibility proof")
    require(
        blender["editable_source_sha256"] == pack["editable_source"]["sha256"]
        and blender["source_preserved"],
        "Stale editable-source proof",
    )
    require(
        blender["target_character_sha256"]
        == native["target_character_sha256"]
        == TARGET_SHA,
        "Foreign target proof",
    )
    require(
        (
            native["skinned_modules"],
            native["static_attachments"],
            native["native_skeletons"],
            native["owner_presence_checks"],
        )
        == (8, 8, 1, 256),
        "Incomplete native owner-presence proof",
    )
    require(
        native["source_free_pck"]
        and not native["source_glbs_available"]
        and native["runtime_modules"] == native["runtime_rigid_attachments"] == 8
        and native["runtime_owner_presence_checks"] == 256,
        "Missing source-free rigid/skinned delivery proof",
    )
    require(
        native["runtime_cache_rejections"] == 9
        and all(
            native[k]
            for k in (
                "stale_import_rejected",
                "tampered_import_rejected",
                "runtime_failure_exit_verified",
                "native_rests_preserved",
                "runtime_native_rests_preserved",
            )
        ),
        "Missing runtime negative controls",
    )
    require(
        native["runtime_rigid_failure_exit_verified"],
        "Missing rigid runtime stale-scene rejection",
    )
    proofs = {r["id"]: r for r in blender["modules"]}
    require(set(proofs) == set(expected), "Incomplete Blender proof")
    for id, module in modules.items():
        v = visible[id]
        require(
            v["sha256"] == module["skinned"]["sha256"]
            and len(v["views"]) == 6
            and v["passed"]
            and v["best_visible_fraction"] >= 0.60
            and abs(v["best_visible_fraction"] - max(x["fraction"] for x in v["views"]))
            < 1e-8,
            "Visibility gate failed or is stale",
        )
        require(
            all(module.get(k) == v for k, v in expected[id].items()),
            "Changed socket/owner/intent declaration: " + id,
        )
        hashes = {}
        for kind, prefix in (
            ("skinned", "skinned"),
            ("attachment", "attachments"),
            ("runtime_scene", "runtime"),
            ("runtime_attachment_scene", "runtime-rigid"),
        ):
            record = module[kind]
            require(
                record["file"]
                == prefix
                + "/"
                + id
                + (".glb" if kind in ("skinned", "attachment") else ".scn"),
                "Wrong artifact route",
            )
            data = checked_file(root, record)
            hashes[kind] = record["sha256"]
            if kind in ("runtime_scene", "runtime_attachment_scene"):
                source_kind = "skinned" if kind == "runtime_scene" else "attachment"
                require(
                    record["source_sha256"] == module[source_kind]["sha256"],
                    "Stale compiled source binding",
                )
            else:
                gltf = document(data)
                require(
                    len(gltf["meshes"]) == 1 and not gltf.get("animations"),
                    "Unexpected body/animation in module",
                )
                require(
                    gltf["asset"]["extras"]["meshvenn_module_asset"]["id"] == id,
                    "Foreign module metadata",
                )
                if kind == "attachment":
                    require(not gltf.get("skins"), "Rigid attachment contains a skin")
                else:
                    require(
                        len(gltf["skins"]) == 1
                        and len(gltf["skins"][0]["joints"]) == 18,
                        "Wrong native rig",
                    )
        require(
            native["module_artifacts"][id] == hashes, "Stale per-module native proof"
        )
        geometry = module["geometry"]
        dims = geometry["dimensions_m"]
        require(
            len(dims) == 3
            and all(
                type(v) in (float, int) and math.isfinite(v) and 0 < v < 2 for v in dims
            ),
            "Invalid measured dimensions",
        )
        require(
            0 < geometry["triangles"] <= 6000
            and geometry["mass_kg"] is None
            and geometry["collision_shape"] is None,
            "Unsupported geometry/physics claim",
        )
        proof = proofs[id]
        require(
            proof["triangles"] == geometry["triangles"]
            and proof["pose_probes"] == 4
            and max(proof["max_source_raw_error_m"], proof["reimport_error_m"]) < 1e-5,
            "Stale module source/pose proof",
        )
    require(
        sum(m["geometry"]["triangles"] for m in modules.values()) < 25000,
        "Pack triangle budget exceeded",
    )
    return pack
