"""Fail-closed identity, color, rig and real host receipts for the patchwork library."""

import base64
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path
import struct

from PIL import Image
from gameplay_delivery import checked_file, require

PACK_ID = "stytch-patchwork-library-v1"
TARGET_SHA = "47bcd4a8d9965584d8fca38399a2e680b6277522061c5dce7f11743b991757f0"
SOURCE_SHA = "cfb09d64305b4cb15e817c3c3e9caa8bc12a2c34dbe2bb40f90556acd92d7267"
PROFILE_SHA = "68f40aaf456ff401641cf875f2944793b40f17821fb3d3a2c1dbdf4cd7def58f"
SNAPSHOT_SHA = "047ccb05f14a8cf8b565907c7ebdb258c4f731cbd64cdf25443eaa38da5fa206"
REFERENCE_SHA = "b289301e810e1cd0ea120be8515cf53ead6d27f1a80ca15601453ad5ad1e7dbf"
PARTITION_SHA = "0e7ad0bbe3eb53591e992c1e446db2ec5f4c80bf27e8bcfffdd2a5408b3c6a2e"
CATALOG = {
    "harvest-arm-imagegen-v1": ("left-arm", "artisan-v1"),
    "artisan-head-imagegen-v1": ("head", "artisan-v1"),
    "trail-boot-l-imagegen-v1": ("left-leg", "nomad-v1"),
    "anchor-sabot-r-imagegen-v1": ("right-leg", "nomad-v1"),
    "celestial-head-imagegen-v1": ("head", "celestial-v1"),
    "celestial-leg-l-v1": ("left-leg", "celestial-v1"),
    "forge-arm-r-imagegen-v1": ("right-arm", "forge-v1"),
    "forge-boot-l-imagegen-v1": ("left-leg", "forge-v1"),
    "amethyst-arm-l-v1": ("left-arm", "amethyst-v1"),
    "amethyst-leg-r-v1": ("right-leg", "amethyst-v1"),
}
BASE_SHA = {
    "harvest-arm-imagegen-v1": "22ef0846d4bc78c0c496e521329434b26fba03c5b8f0060c6a4a1225ffdb91a4",
    "artisan-head-imagegen-v1": "4441880a126192abe4ac1d7040a0806dff9be1d20f45a53ca27458c1cca7f871",
    "trail-boot-l-imagegen-v1": "a1b997f1303fac38e50d19c863573bdf526ad4f0e14a9620b565ecb9c508a037",
    "anchor-sabot-r-imagegen-v1": "bed9f5afe5fe8363bdc1535fae831faf8b3127f1a759155281eb6c901c13fcff",
}
CHAINS = {
    "head": ["spine", "chest", "neck", "head"],
    "left-arm": ["upper_arm.L", "forearm.L", "hand.L"],
    "right-arm": ["upper_arm.R", "forearm.R", "hand.R"],
    "left-leg": ["thigh.L", "shin.L", "foot.L"],
    "right-leg": ["thigh.R", "shin.R", "foot.R"],
}
PARENTS = {
    "root": None,
    "pelvis": "root",
    "spine": "pelvis",
    "chest": "spine",
    "neck": "chest",
    "head": "neck",
    **{
        n
        + "."
        + s: p + "." + s if p in ("upper_arm", "forearm", "thigh", "shin") else p
        for s in ("L", "R")
        for n, p in (
            ("upper_arm", "chest"),
            ("forearm", "upper_arm"),
            ("hand", "forearm"),
            ("thigh", "pelvis"),
            ("shin", "thigh"),
            ("foot", "shin"),
        )
    },
}


def canonical_hash(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def bounded(value, limit):
    return type(value) in (int, float) and math.isfinite(value) and 0 <= value <= limit


def validate_style_sets(groups, modules):
    """The generic style grouping contract permits two or three distinct members."""
    by_id = {m["id"]: m for m in modules}
    seen = []
    ids = []
    require(len(by_id) == len(modules), "Duplicate module identity")
    for group in groups:
        members = group["module_ids"]
        ids.append(group["set_id"])
        require(
            isinstance(members, list)
            and 2 <= len(members) <= 3
            and len(set(members)) == len(members),
            "Style sets need two or three distinct members",
        )
        require(set(members) <= set(by_id), "Unknown style set member")
        require(
            group["gameplay_bonus"] is None
            and all(
                group.get(k) is None for k in ("stats", "bonuses", "gameplay_stats")
            ),
            "Style membership cannot infer gameplay bonuses",
        )
        require(
            all(by_id[id].get("set_id") in (None, group["set_id"]) for id in members),
            "Foreign style membership",
        )
        require(
            len({by_id[id]["replaces_region"] for id in members}) == len(members),
            "Style members cannot conflict on one body region",
        )
        seen.extend(members)
    require(
        len(ids) == len(set(ids))
        and len(seen) == len(set(seen))
        and set(seen) == set(by_id),
        "Style groups must cover unique module memberships",
    )
    return [len(group["module_ids"]) for group in groups]


def glb_document(raw):
    require(
        len(raw) >= 28 and struct.unpack_from("<4sII", raw) == (b"glTF", 2, len(raw)),
        "Invalid GLB header",
    )
    size, kind = struct.unpack_from("<II", raw, 12)
    require(
        kind == 0x4E4F534A and size > 0 and size % 4 == 0 and 20 + size + 8 <= len(raw),
        "Invalid GLB JSON chunk",
    )
    doc = json.loads(raw[20 : 20 + size])
    offset = 20 + size
    count, kind = struct.unpack_from("<II", raw, offset)
    require(
        kind == 0x004E4942 and offset + 8 + count == len(raw),
        "Invalid embedded GLB binary",
    )
    return doc, raw[offset + 8 :]


def multiply(a, b):
    return [
        [sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)
    ]


def transform(node):
    if "matrix" in node:
        flat = node["matrix"]
        require(len(flat) == 16, "Invalid node matrix")
        return [[flat[c * 4 + r] for c in range(4)] for r in range(4)]
    x, y, z, w = node.get("rotation", [0, 0, 0, 1])
    scale = node.get("scale", [1, 1, 1])
    t = node.get("translation", [0, 0, 0])
    rot = [
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ]
    return [[rot[r][c] * scale[c] for c in range(3)] + [t[r]] for r in range(3)] + [
        [0, 0, 0, 1]
    ]


def check_profile(doc, binary, profile):
    skin = doc["skins"][0]
    joints = skin["joints"]
    names = [doc["nodes"][i]["name"] for i in joints]
    require(
        len(joints) == len(set(joints)) == len(set(names)) == 18
        and set(names) == set(profile) == set(PARENTS),
        "Native joint identities changed",
    )
    parents = {}
    for i, node in enumerate(doc["nodes"]):
        for child in node.get("children", []):
            require(child not in parents, "Ambiguous node parent")
            parents[child] = i
    cache = {}
    active = set()

    def world(index):
        require(index not in active, "Cyclic node hierarchy")
        if index not in cache:
            active.add(index)
            local = transform(doc["nodes"][index])
            cache[index] = (
                multiply(world(parents[index]), local) if index in parents else local
            )
            active.remove(index)
        return cache[index]

    accessor = doc["accessors"][skin["inverseBindMatrices"]]
    require(
        accessor["componentType"] == 5126
        and accessor["type"] == "MAT4"
        and accessor["count"] == 18
        and "sparse" not in accessor,
        "Invalid inverse bind matrices",
    )
    view = doc["bufferViews"][accessor["bufferView"]]
    start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    stride = view.get("byteStride", 64)
    require(
        view.get("buffer", 0) == 0
        and stride >= 64
        and start >= view.get("byteOffset", 0)
        and start + 17 * stride + 64
        <= view.get("byteOffset", 0) + view["byteLength"]
        <= len(binary),
        "Inverse bind matrices exceed GLB buffer",
    )
    for i, (index, name) in enumerate(zip(joints, names)):
        parent = parents.get(index)
        bone_parent = doc["nodes"][parent]["name"] if parent in joints else None
        require(bone_parent == PARENTS[name], "Native bone hierarchy changed")
        actual = [v for row in world(index) for v in row] + list(
            struct.unpack_from("<16f", binary, start + i * stride)
        )
        expected = [v for row in profile[name]["world"] for v in row] + profile[name][
            "inverse_bind"
        ]
        require(
            len(expected) == 32
            and all(math.isfinite(v) for v in actual + expected)
            and max(abs(a - b) for a, b in zip(actual, expected)) < 2e-5,
            "Native rest or inverse bind changed",
        )


def image_payload(doc, binary, image):
    if "bufferView" in image:
        view = doc["bufferViews"][image["bufferView"]]
        start = view.get("byteOffset", 0)
        size = view["byteLength"]
        require(
            view.get("buffer", 0) == 0
            and start >= 0
            and size > 0
            and start + size <= len(binary),
            "Image exceeds embedded GLB buffer",
        )
        return binary[start : start + size]
    uri = image.get("uri", "")
    require(
        uri.startswith("data:") and ";base64," in uri,
        "External material image not embedded",
    )
    return base64.b64decode(uri.split(",", 1)[1], validate=True)


def check_surface_colors(root, module, doc, binary):
    surfaces = module["appearance"]["surface_albedo"]
    primitives = doc["meshes"][0]["primitives"]
    require(
        len(surfaces) == module["geometry"]["primitives"] == len(primitives)
        and sorted(r["surface"] for r in surfaces) == list(range(len(primitives))),
        "Incomplete or repeated surface color proof",
    )
    for surface in surfaces:
        record = surface["texture"]
        staged_bytes = checked_file(root, record)
        require(
            type(record["width"]) is int
            and type(record["height"]) is int
            and 0 < record["width"] * record["height"] <= 4194304,
            "Invalid bounded texture dimensions",
        )
        primitive = primitives[surface["surface"]]
        mat = doc["materials"][primitive["material"]]
        texture = doc["textures"][
            mat["pbrMetallicRoughness"]["baseColorTexture"]["index"]
        ]
        embedded = Image.open(
            BytesIO(image_payload(doc, binary, doc["images"][texture["source"]]))
        )
        require(
            embedded.size == (record["width"], record["height"]),
            "GLB image dimensions changed",
        )
        rgba = embedded.convert("RGBA")
        require(
            hashlib.sha256(rgba.tobytes()).hexdigest() == record["pixel_sha256_rgba8"],
            "Actual GLB color pixels changed",
        )
        staged = Image.open(BytesIO(staged_bytes)).convert("RGBA")
        require(
            staged.size == rgba.size and staged.tobytes() == rgba.tobytes(),
            "Staged image differs from actual module pixels",
        )


def check_head_proof(seam, head, pack, partition):
    require(
        seam["passed"] is True
        and seam["synthetic_negative_weights"] is False
        and seam["synthetic_negative_offset"] is False,
        "Synthetic/failed head partition evidence",
    )
    require(
        seam["source_blend_sha256"] == pack["editable_source"]["sha256"]
        and seam["module_glb_sha256"] == head["skinned"]["sha256"]
        and seam["module_id"] == head["id"],
        "Stale head source/module proof",
    )
    ids = partition["head_face_indices"]
    require(
        len(ids) == len(set(ids)) == 1134
        and hashlib.sha256(json.dumps(ids, separators=(",", ":")).encode()).hexdigest()
        == seam["head_face_indices_sha256"],
        "Partition face identity changed",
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
        "Incomplete head collar coverage",
    )
    for key in (
        "partition_exact",
        "source_face_union_exact",
        "other_four_regions_preserved",
        "upper_collar_rigid_head_identity",
        "source_preserved",
    ):
        require(seam[key] is True, "Missing collar property: " + key)
    require(
        bounded(seam["max_lower_seam_gap_m"], 1e-6)
        and bounded(seam["max_upper_copied_seam_gap_m"], 1e-6),
        "Collar seam gap exceeds bound",
    )
    require(
        bounded(seam["upper_collar_min_margin_m"], 1.0)
        and seam["upper_collar_min_margin_m"] >= 1e-4
        and seam["upper_containment_margin_m"] == 1e-4,
        "Unqualified upper collar containment",
    )
    probes = seam["pose_probes"]
    require(
        len(probes) == len({p["id"] for p in probes}) == 21
        and all(
            bounded(p["lower_seam_max_gap_m"], 1e-6)
            and bounded(p["upper_copied_seam_max_gap_m"], 1e-6)
            for p in probes
        ),
        "Incomplete head/neck pose evidence",
    )


def _verify(root):
    read = lambda name: json.loads((root / name).read_bytes())
    pack = read("pack.json")
    target = pack["target"]
    require(
        pack["contract"] == "meshvenn.sketch.module-pack"
        and pack["version"] == 1
        and pack["pack_id"] == PACK_ID,
        "Wrong style library",
    )
    require(
        pack["verification_status"] == "unknown"
        and pack.get("consumer_admission", False) is False,
        "Unsupported asset acceptance",
    )
    require(
        target["character_sha256"] == TARGET_SHA
        and target["source_sha256"] == SOURCE_SHA
        and target["source_snapshot_sha256"] == SNAPSHOT_SHA,
        "Foreign native source identity",
    )
    require(
        canonical_hash(target["joint_profile"]) == PROFILE_SHA,
        "Changed declared native profile",
    )
    require(
        target["coordinates"]
        == dict(
            units="meters",
            up_axis="Y",
            forward_axis="+Z",
            handedness="right",
            normalization=dict(
                convention="meshvenn-height-v1",
                normalized_height=False,
                target_height=None,
                scale=1.0,
            ),
        ),
        "Reference frame/normalization changed",
    )
    require(
        pack["editable_source"]["file"] == "source.blend", "Wrong editable source route"
    )
    checked_file(root, pack["editable_source"])
    hero = pack["assembled_character"]
    require(
        hero["file"] == "hero-character.glb"
        and hero["consumer_admission"] is False
        and hero["preset_id"] == pack["default_preset"],
        "Unqualified or unidentified hero assembly",
    )
    checked_file(root, hero)
    reference = target["assembly_reference"]
    require(
        reference["file"] == "reference-preview.glb"
        and reference["sha256"] == REFERENCE_SHA
        and reference["partition_sha256"] == PARTITION_SHA
        and reference["source_character_sha256"] == TARGET_SHA
        and reference["consumer_admission"] is False
        and reference["route"] == "producer-preview-exact-face-partition",
        "Derived reference cannot impersonate original source",
    )
    ref_raw = checked_file(root, reference)
    ref_doc, ref_binary = glb_document(ref_raw)
    check_profile(ref_doc, ref_binary, target["joint_profile"])
    require(
        hashlib.sha256((root / "reference-partition.json").read_bytes()).hexdigest()
        == PARTITION_SHA,
        "Changed partition bytes",
    )
    partition = read("reference-partition.json")
    require(
        partition["original_source_modified"] is False
        and partition["consumer_region_admitted"] is False
        and abs(partition["cut"]["point_source_local"][2] - 1.45) < 1e-6
        and partition["cut"]["normal_source_local"] == [0, 0, 1],
        "Relabelled or admitted native partition",
    )
    require(
        target["region_nodes"]
        == {
            r: "Cloth_" + r.replace("-", "_")
            for r in (
                "body-core",
                "head",
                "left-arm",
                "right-arm",
                "left-leg",
                "right-leg",
            )
        },
        "Independent original regions changed",
    )
    modules = pack["modules"]
    by_id = {m["id"]: m for m in modules}
    require(
        len(modules) == len(by_id) == 10 and set(by_id) == set(CATALOG),
        "Incomplete/duplicate library identities",
    )
    sizes = validate_style_sets(pack["style_sets"], modules)
    require(
        {s["set_id"] for s in pack["style_sets"]} == {v[1] for v in CATALOG.values()},
        "Unknown style sets",
    )
    for group in pack["style_sets"]:
        require(
            all(CATALOG[id][1] == group["set_id"] for id in group["module_ids"]),
            "Wrong authored style membership",
        )
    choices = pack["presets"]
    by_preset = {p["id"]: p for p in choices}
    require(
        len(choices) == len(by_preset) == 5 and pack["default_preset"] in by_preset,
        "Unknown or repeated library preset",
    )
    for choice in choices:
        ids = choice["module_ids"]
        require(
            isinstance(ids, list)
            and 2 <= len(ids) <= 5
            and len(ids) == len(set(ids))
            and set(ids) <= set(by_id),
            "Unknown/repeated preset members",
        )
        require(
            len({by_id[id]["replaces_region"] for id in ids}) == len(ids),
            "Preset equips two modules on one region",
        )
    require(
        pack["assembly_rules"]
        == dict(
            maximum_replacements_per_region=1,
            simultaneous_catalogue_loadout=False,
            gameplay_bonus=None,
        ),
        "Catalogue cannot be one ten-module loadout",
    )
    native, blender, seams = (
        read("godot-validation.json"),
        read("validation.json"),
        read("head-partitions.json"),
    )
    require(
        native["native_reference_route"] == "derived-producer-preview"
        and native["native_reference_sha256"] == reference["sha256"],
        "Stale native reference route",
    )
    require(
        native["target_character_sha256"]
        == blender["target_character_sha256"]
        == TARGET_SHA
        and blender["source_preserved"] is True
        and blender["editable_source_sha256"] == pack["editable_source"]["sha256"],
        "Stale source/native proof",
    )
    require(
        native["skinned_modules"] == native["runtime_modules"] == 10
        and native["native_skeletons"] == 1
        and native["static_attachments"] == native["runtime_rigid_attachments"] == 0
        and native["owner_presence_checks"]
        == native["runtime_owner_presence_checks"]
        == 320,
        "Incomplete native library coverage",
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
    require(
        native["style_sets_verified"] == 5 and native["exact_duo_sizes"] == sizes,
        "Missing native style-group proof",
    )
    require(
        native["runtime_native_reference_sha256"] == reference["sha256"]
        and native["runtime_style_sets_verified"] == 5,
        "Stale runtime derived reference or style groups",
    )
    require(
        native["verification_status"] == "unknown"
        and native["consumer_admission"] is False,
        "Native receipts cannot infer consumer admission",
    )
    require(
        native["individual_install_remove_cycles"]
        == native["runtime_individual_install_remove_cycles"]
        == 10
        and native["runtime_missing_region_negative_verified"] is True,
        "Missing individual lifecycle or missing-region negative proof",
    )
    module_count = sum(len(p["module_ids"]) for p in choices)
    for key in ("body_assembly", "runtime_body_assembly"):
        proof = native[key]
        require(
            proof["ok"] is True
            and proof["preset_count"] == 5
            and proof["presence_frames"] == 160
            and proof["mask_checks"] == module_count * 32
            and proof["install_remove_cycles"] == module_count
            and proof["negative_actions"] >= 5
            and proof["original_state_preserved"] is True
            and proof["torso_visibility_preserved"] is True,
            "Incomplete native preset/state coverage",
        )
        items = proof["presets"]
        receipt = {p["id"]: p for p in items}
        require(
            len(items) == len(receipt) == 5 and set(receipt) == set(by_preset),
            "Missing native preset identities",
        )
        for id, choice in by_preset.items():
            row = receipt[id]
            require(
                row["modules"] == choice["module_ids"]
                and row["regions"]
                == [by_id[m]["replaces_region"] for m in choice["module_ids"]]
                and row["presence_frames"] == 32
                and row["owner_presence_checks"] == len(choice["module_ids"]) * 32
                and all(
                    row[k] is True
                    for k in (
                        "original_state_preserved",
                        "torso_visibility_preserved",
                        "same_region_conflict_rejected",
                    )
                ),
                "Stale native preset selection/state",
            )
    proofs = {m["id"]: m for m in blender["modules"]}
    require(
        len(blender["modules"]) == len(proofs) == 10
        and set(proofs) == set(by_id)
        and set(native["module_artifacts"]) == set(by_id),
        "Missing per-module host evidence",
    )
    require(
        isinstance(seams, list)
        and len(seams) == 2
        and {p["module_id"] for p in seams}
        == {id for id, m in by_id.items() if m["replaces_region"] == "head"},
        "Missing two-head partition evidence",
    )
    for seam in seams:
        check_head_proof(seam, by_id[seam["module_id"]], pack, partition)
    total = 0
    probes = 0
    for id, module in by_id.items():
        region = CATALOG[id][0]
        require(
            module["category"] == "replacement"
            and module["replaces_region"] == module["owner_region"] == region
            and module["native_chain"] == CHAINS[region]
            and module["parent_joint"] == CHAINS[region][0 if region != "head" else 3]
            and module["socket_id"] is None
            and "attachment" not in module,
            "Wrong whole-region binding",
        )
        require(
            all(
                module.get(k) is None
                for k in ("gameplay_bonus", "gameplay_stats", "stats", "bonuses")
            ),
            "Module cannot infer gameplay statistics",
        )
        hashes = {}
        for key, prefix, ext in (
            ("skinned", "skinned", "glb"),
            ("runtime_scene", "runtime", "scn"),
        ):
            record = module[key]
            require(
                record["file"] == f"{prefix}/{id}.{ext}", "Wrong module asset route"
            )
            raw = checked_file(root, record)
            hashes[key] = record["sha256"]
            if key == "skinned":
                doc, binary = glb_document(raw)
                require(
                    len(doc["meshes"]) == len(doc["skins"]) == 1
                    and not doc.get("animations"),
                    "Unexpected body or animation in module",
                )
                check_profile(doc, binary, target["joint_profile"])
                meta = doc["asset"]["extras"]["meshvenn_module_asset"]
                require(
                    meta["id"] == id
                    and meta["replaces_region"] == region
                    and meta["target_character_sha256"] == TARGET_SHA,
                    "Changed embedded module identity",
                )
            else:
                require(
                    record["source_sha256"] == module["skinned"]["sha256"],
                    "Stale runtime source",
                )
        if id in BASE_SHA:
            require(
                module["skinned"]["sha256"] == BASE_SHA[id],
                "Base GLB bytes must stay immutable",
            )
        require(
            native["module_artifacts"][id] == hashes,
            "Stale per-module native artifact proof",
        )
        geometry = module["geometry"]
        p = proofs[id]
        require(
            geometry["mass_kg"] is None
            and geometry["collision_shape"] is None
            and geometry["triangles"] == p["triangles"] < 40000
            and geometry["primitives"] == p["primitives"],
            "Unqualified physics or geometry",
        )
        require(
            set(module["skinned"]["deform_bones"]) == set(CHAINS[region])
            and p["pose_probes"] == len(CHAINS[region]) * 4
            and bounded(p["max_source_raw_error_m"], 1e-5)
            and bounded(p["reimport_error_m"], 1e-5),
            "Failed raw/export deformation proof",
        )
        total += geometry["triangles"]
        probes += p["pose_probes"]
        check_surface_colors(root, module, doc, binary)
    require(
        total == blender["total_triangles"] and probes == 128,
        "Wrong total native pose coverage",
    )
    return pack


def verify(folder):
    try:
        return _verify(Path(folder))
    except ValueError:
        raise
    except (
        OSError,
        KeyError,
        TypeError,
        IndexError,
        struct.error,
        OverflowError,
    ) as exc:
        raise ValueError(
            "Incomplete or invalid style library evidence: " + str(exc)
        ) from exc
