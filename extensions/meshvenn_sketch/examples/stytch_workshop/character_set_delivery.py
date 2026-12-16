"""Identity and real producer receipts for the complete image-derived style set."""

import hashlib
from io import BytesIO
import math
import struct
from PIL import Image
import json
from pathlib import Path
from gameplay_delivery import checked_file, document, require

PACK_ID = "stytch-imagegen-character-set-v1"
TARGET_SHA = "47bcd4a8d9965584d8fca38399a2e680b6277522061c5dce7f11743b991757f0"


def verify(folder):
    root = Path(folder)
    read = lambda name: json.loads((root / name).read_bytes())
    pack = read("pack.json")
    require(
        pack["contract"] == "meshvenn.sketch.module-pack"
        and pack["version"] == 1
        and pack["pack_id"] == PACK_ID,
        "Wrong character set",
    )
    require(
        pack["target"]["character_sha256"] == TARGET_SHA
        and pack["verification_status"] == "unknown",
        "Changed source or acceptance claim",
    )
    require(
        pack["target"]["source_sha256"]
        == "cfb09d64305b4cb15e817c3c3e9caa8bc12a2c34dbe2bb40f90556acd92d7267",
        "Foreign saved reference source",
    )
    require(
        pack["target"]["coordinates"]["normalization"]
        == dict(
            convention="meshvenn-height-v1",
            normalized_height=False,
            target_height=None,
            scale=1.0,
        ),
        "Reference normalization changed",
    )
    checked_file(root, pack["editable_source"])
    checked_file(root, pack["assembled_character"])
    reference = pack["target"]["assembly_reference"]
    require(
        reference["file"] == "reference-preview.glb"
        and reference["source_character_sha256"] == TARGET_SHA
        and reference["consumer_admission"] is False,
        "Derived preview cannot impersonate the consumer source",
    )
    checked_file(root, reference)
    require(
        hashlib.sha256((root / "reference-partition.json").read_bytes()).hexdigest()
        == reference["partition_sha256"],
        "Stale partition bytes",
    )
    require(len({m["id"] for m in pack["modules"]}) == 4, "Duplicate module identities")
    require(
        len(pack["modules"]) == 4
        and {m["replaces_region"] for m in pack["modules"]}
        == {"head", "left-arm", "left-leg", "right-leg"},
        "Missing or duplicate whole replacements",
    )
    require(
        pack["target"]["region_nodes"]["head"] == "Cloth_head"
        and pack["target"]["region_nodes"]["body-core"] == "Cloth_body_core",
        "Head must have independent visibility",
    )
    native, blender, seam = (
        read("godot-validation.json"),
        read("validation.json"),
        read("character-partition.json"),
    )
    require(
        native["native_reference_route"] == "derived-producer-preview"
        and native["native_reference_sha256"] == reference["sha256"],
        "Derived reference identity lost",
    )
    require(
        blender["source_preserved"]
        and blender["editable_source_sha256"] == pack["editable_source"]["sha256"],
        "Stale source evidence",
    )
    require(
        native["target_character_sha256"]
        == blender["target_character_sha256"]
        == TARGET_SHA,
        "Foreign native proof",
    )
    require(
        native["skinned_modules"] == native["runtime_modules"] == 4
        and native["native_skeletons"] == 1
        and native["owner_presence_checks"]
        == native["runtime_owner_presence_checks"]
        == 128,
        "Wrong native set coverage",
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
        require(native[key] is True, "Missing native gate: " + key)
    require(
        native["source_glbs_available"] is False
        and native["runtime_cache_rejections"] == 9,
        "Missing source-free negatives",
    )
    for key in ("body_assembly", "runtime_body_assembly"):
        a = native[key]
        require(
            a["ok"]
            and a["mask_checks"] == 128
            and a["install_remove_cycles"] == 5
            and a["negative_actions"] == 8
            and a["original_state_preserved"]
            and a["torso_visibility_preserved"],
            "Missing independent head/body replacement proof",
        )
    proofs = {m["id"]: m for m in blender["modules"]}
    triangles = 0
    for module in pack["modules"]:
        require(
            module["category"] == "replacement"
            and module["owner_region"] == module["replaces_region"]
            and module["socket_id"] is None
            and "attachment" not in module,
            "Wrong replacement route",
        )
        hashes = {}
        for key in ("skinned", "runtime_scene"):
            record = module[key]
            data = checked_file(root, record)
            hashes[key] = record["sha256"]
            if key == "skinned":
                doc = document(data)
                json_size = struct.unpack_from("<I", data, 12)[0]
                bin_start = 20 + json_size + 8
                binary = data[bin_start:]
                require(
                    len(doc["meshes"]) == len(doc["skins"]) == 1
                    and len(doc["skins"][0]["joints"]) == 18
                    and not doc.get("animations"),
                    "Unexpected body or rig",
                )
            else:
                require(
                    record["source_sha256"] == module["skinned"]["sha256"],
                    "Stale runtime",
                )
        require(
            native["module_artifacts"][module["id"]] == hashes, "Stale per-module proof"
        )
        g = module["geometry"]
        p = proofs[module["id"]]
        require(
            g["mass_kg"] is None
            and g["collision_shape"] is None
            and g["triangles"] == p["triangles"] < 40000,
            "Unqualified physics/budget",
        )
        require(
            p["pose_probes"] == len(module["skinned"]["deform_bones"]) * 4
            and max(p["max_source_raw_error_m"], p["reimport_error_m"]) < 1e-5,
            "Export/deformation error",
        )
        triangles += g["triangles"]
        surfaces = module["appearance"]["surface_albedo"]
        primitives = doc["meshes"][0]["primitives"]
        require(
            len(surfaces) == g["primitives"] == len(primitives)
            and sorted(r["surface"] for r in surfaces) == list(range(len(primitives))),
            "Incomplete or duplicate color surface checks",
        )
        for surface in surfaces:
            record = surface["texture"]
            texture_bytes = checked_file(root, record)
            primitive = primitives[surface["surface"]]
            index = doc["materials"][primitive["material"]]["pbrMetallicRoughness"][
                "baseColorTexture"
            ]["index"]
            image = doc["images"][doc["textures"][index]["source"]]
            view = doc["bufferViews"][image["bufferView"]]
            start = view.get("byteOffset", 0)
            rgba = Image.open(
                BytesIO(binary[start : start + view["byteLength"]])
            ).convert("RGBA")
            require(
                rgba.width == record["width"]
                and rgba.height == record["height"]
                and hashlib.sha256(rgba.tobytes()).hexdigest()
                == record["pixel_sha256_rgba8"],
                "Color identity differs from actual module GLB",
            )
            staged = Image.open(BytesIO(texture_bytes)).convert("RGBA")
            require(
                staged.size == rgba.size and staged.tobytes() == rgba.tobytes(),
                "Color receipt cannot reuse a changed projected image",
            )
    require(triangles < 120000, "Set budget exceeded")
    require(
        seam["passed"]
        and seam["synthetic_negative_weights"] is False
        and seam["synthetic_negative_offset"] is False,
        "Missing true collar partition proof",
    )
    head = next(m for m in pack["modules"] if m["replaces_region"] == "head")
    require(
        seam["source_blend_sha256"] == pack["editable_source"]["sha256"]
        and seam["module_glb_sha256"] == head["skinned"]["sha256"]
        and seam["module_id"] == head["id"],
        "Stale collar source or module identity",
    )
    partition = read("reference-partition.json")
    require(
        partition["original_source_modified"] is False
        and partition["consumer_region_admitted"] is False,
        "Partition cannot modify or admit the source",
    )
    head_ids = partition["head_face_indices"]
    require(
        len(head_ids) == len(set(head_ids)) == 1134
        and hashlib.sha256(
            json.dumps(head_ids, separators=(",", ":")).encode()
        ).hexdigest()
        == seam["head_face_indices_sha256"],
        "Partition cannot reuse old collar geometry proof",
    )
    require(
        abs(partition["cut"]["point_source_local"][2] - 1.45) < 1e-6
        and partition["cut"]["normal_source_local"] == [0, 0, 1],
        "Relabelled head cut",
    )
    require(
        head["reference_seam"]["cut_z"] == seam["cut_z"] == 1.45
        and head["reference_seam"]["top_z"] == seam["top_z"] == 1.53,
        "Relabelled collar boundaries",
    )
    require(
        seam["copied_collar_faces"] == 481
        and seam["lower_boundary_vertices"] == 40
        and seam["upper_boundary_vertices"]
        == seam["upper_collar_contained_vertices"]
        == 27,
        "Incomplete real collar coverage",
    )
    for key in (
        "partition_exact",
        "source_face_union_exact",
        "other_four_regions_preserved",
        "upper_collar_rigid_head_identity",
        "source_preserved",
    ):
        require(seam[key] is True, "Missing collar property: " + key)
    bounded = (
        lambda value, limit: type(value) in (int, float)
        and math.isfinite(value)
        and 0 <= value <= limit
    )
    require(
        bounded(seam["max_lower_seam_gap_m"], 1e-6)
        and bounded(seam["max_upper_copied_seam_gap_m"], 1e-6),
        "Collar seam gap exceeds bound",
    )
    require(
        seam["upper_collar_min_margin_m"] >= 1e-4
        and seam["upper_containment_margin_m"] == 1e-4,
        "Unqualified upper seam containment",
    )
    require(
        len(seam["pose_probes"]) == 21
        and len({p["id"] for p in seam["pose_probes"]}) == 21
        and all(
            bounded(p["lower_seam_max_gap_m"], 1e-6)
            and bounded(p["upper_copied_seam_max_gap_m"], 1e-6)
            for p in seam["pose_probes"]
        ),
        "Missing full head/neck pose evidence",
    )
    return pack
