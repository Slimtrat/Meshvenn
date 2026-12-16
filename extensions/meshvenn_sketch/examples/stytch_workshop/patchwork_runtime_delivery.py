"""Validate the naked patchwork runtime delivery, without Blender or a native DLL."""

import hashlib
import json
from pathlib import Path

from PIL import Image

from . import patchwork_runtime as base

BASE_SHA = "725100edc88a1b63276595e6e3f0b407b965deeff3d42ce111cf6a828a337c52"
MANIFEST_SHA = "b25232901dd6d317f2c755b049397ed0451507f6f224c15f9ac07d5b41996dba"
LIBRARY_SHA = "d2b14cec6fe7015a5c37af5182b1447329b72aa2ea593527b0b0482956d5e14f"
CATALOG_ID = "stytch-body-torso-runtime-v1"
RUNTIME_CONTRACT = "meshvenn.patchwork.runtime"
SEMANTICS = {
    "body_selection": "typed-body-seed-only-sha256-v1",
    "generation_number": "caller-owned-positive-integer-badge-only",
    "death": "caller-increments-number; same-body-seed-retains-material-and-tiling",
    "abandon": "caller-selects-new-body-seed-and-resets-number-to-one",
    "persistence_owner": "consumer",
    "relics_owner": "consumer",
    "global_counter": False,
    "gameplay_bonus": None,
}


V1_PACK_ID = "stytch-patchwork-runtime-v1"
V2_PACK_ID = "stytch-patchwork-runtime-v2"
V1_NEGATIVES = {
    "old_base",
    "bad_metadata",
    "missing_head",
    "missing_uv2",
    "reversed_face",
}
V2_TAG_NEGATIVES = {
    "untagged_runtime",
    "missing_region_id",
    "missing_region_role",
    "wrong_region_id",
    "wrong_region_role",
    "swapped_region_roles",
}


def profile(folder):
    """Select an immutable producer route, never infer a version from a filename."""
    identity = json.loads((Path(folder) / "manifest.json").read_bytes()).get("pack_id")
    if identity == V1_PACK_ID:
        return dict(
            pack_id=identity,
            verify=base.verify,
            base_sha=BASE_SHA,
            manifest_sha=MANIFEST_SHA,
            require_region_tags=False,
        )
    if identity == V2_PACK_ID:
        from . import patchwork_runtime_v2 as current

        return dict(
            pack_id=identity,
            verify=current.verify,
            base_sha=current.BASE_SHA,
            manifest_sha=current.MANIFEST_SHA,
            require_region_tags=True,
        )
    raise ValueError("Unsupported naked-runtime producer identity")


def negative_controls(pack_id):
    if pack_id == V1_PACK_ID:
        return V1_NEGATIVES
    if pack_id == V2_PACK_ID:
        return V1_NEGATIVES | V2_TAG_NEGATIVES
    raise ValueError("Unsupported native negative-control profile")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def write_json(path, value):
    Path(path).write_text(
        json.dumps(value, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def artifact(folder, record, expected_file):
    if not isinstance(record, dict) or record.get("file") != expected_file:
        raise ValueError("Unexpected artifact route: " + expected_file)
    raw = (folder / expected_file).read_bytes()
    if digest(raw) != record.get("sha256"):
        raise ValueError("Artifact SHA256 differs: " + expected_file)
    return raw


def finalize(folder, helper):
    """Pin a separately owned delivery wrapper; never rewrite the base manifest."""
    folder = Path(folder)
    selected = profile(folder)
    manifest = selected["verify"](folder)
    destination = folder / "helpers/patchwork_torso_runtime.gd"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(Path(helper).read_bytes())
    record = lambda file: dict(file=file, sha256=digest((folder / file).read_bytes()))
    wrapper = {
        "contract": RUNTIME_CONTRACT,
        "version": 1,
        "pack_id": selected["pack_id"],
        "base_manifest": record("manifest.json"),
        "base": record("character.glb"),
        "catalog": record("torso/catalog.json"),
        "vectors": record("torso/vectors.json"),
        "applicator": record("helpers/patchwork_torso_runtime.gd"),
        "uv2_contract": manifest["torso_uv2"],
        "module_dependency": {
            "pack_id": "stytch-patchwork-library-v1",
            "pack_manifest_sha256": LIBRARY_SHA,
            "included": False,
            "required_only_for_equipped_modules": True,
        },
        "state_semantics": SEMANTICS,
        "consumer_admission": False,
        "consumer_default": False,
        "verification_status": "unknown",
        "gameplay_bonus": None,
    }
    write_json(folder / "runtime.json", wrapper)
    verify(folder, require_validation=False)
    return wrapper


def verify(folder, *, require_validation=True):
    folder = Path(folder)
    selected = profile(folder)
    manifest = selected["verify"](folder)
    if digest((folder / "manifest.json").read_bytes()) != selected["manifest_sha"]:
        raise ValueError("Exact frozen base manifest identity differs")
    runtime = json.loads((folder / "runtime.json").read_bytes())
    if runtime.get("contract") != RUNTIME_CONTRACT or runtime.get("version") != 1:
        raise ValueError("Unsupported runtime delivery wrapper")
    if runtime.get("pack_id") != selected["pack_id"]:
        raise ValueError("Wrong runtime pack identity")
    for key, file in (
        ("base_manifest", "manifest.json"),
        ("base", "character.glb"),
        ("catalog", "torso/catalog.json"),
        ("vectors", "torso/vectors.json"),
        ("applicator", "helpers/patchwork_torso_runtime.gd"),
    ):
        artifact(folder, runtime.get(key), file)
    if (
        runtime["base"]["sha256"] != selected["base_sha"]
        or runtime["base_manifest"]["sha256"] != selected["manifest_sha"]
    ):
        raise ValueError("Wrong base or manifest identity")
    if runtime.get("uv2_contract") != manifest["torso_uv2"]:
        raise ValueError("UV2 contract differs from actual naked base")
    if runtime.get("module_dependency") != dict(
        pack_id="stytch-patchwork-library-v1",
        pack_manifest_sha256=LIBRARY_SHA,
        included=False,
        required_only_for_equipped_modules=True,
    ):
        raise ValueError("External library identity or inclusion policy changed")
    if runtime.get("state_semantics") != SEMANTICS:
        raise ValueError("Body selection/generation ownership changed")
    if (
        runtime.get("verification_status") != "unknown"
        or runtime.get("gameplay_bonus", 1) is not None
    ):
        raise ValueError("Runtime scope must remain unqualified and cosmetic")
    if (
        runtime.get("consumer_admission") is not False
        or runtime.get("consumer_default") is not False
    ):
        raise ValueError("Producer delivery cannot admit a consumer default")
    catalog = json.loads((folder / "torso/catalog.json").read_bytes())
    if (
        catalog.get("contract") != "meshvenn.patchwork.torso-catalog"
        or catalog.get("catalog_id") != CATALOG_ID
    ):
        raise ValueError("Wrong torso catalog contract")
    if (
        catalog.get("selection_policy") != SEMANTICS["body_selection"]
        or catalog.get("consumer_admission") is not False
    ):
        raise ValueError("Generation must not drive material selection")
    textures = catalog.get("textures", [])
    if len(textures) != 3 or {x.get("id") for x in textures} != {
        "canvas-cream",
        "canvas-night",
        "leather-wine",
    }:
        raise ValueError("Expected the three explicit torso fabrics")
    for texture in textures + [catalog["wear_mask"]]:
        file = texture.get("file", "")
        if file not in {
            "inputs/" + name + ".png"
            for name in ("canvas-cream", "canvas-night", "leather-wine", "wear-mask")
        }:
            raise ValueError("Unexpected texture path")
        path = folder / "torso" / file
        if digest(path.read_bytes()) != texture.get("sha256"):
            raise ValueError("Texture file SHA differs")
        with Image.open(path) as image:
            rgba = image.convert("RGBA")
            if rgba.size != (texture.get("width"), texture.get("height")) or digest(
                rgba.tobytes()
            ) != texture.get("pixel_sha256_rgba8"):
                raise ValueError("Texture dimensions or actual RGBA pixels differ")
    if require_validation:
        report = json.loads((folder / "godot-validation.json").read_bytes())
        if (
            report.get("contract") != "meshvenn.patchwork.runtime-validation"
            or report.get("passed") is not True
        ):
            raise ValueError("Native qualification proof missing")
        if report.get("runtime_wrapper_sha256") != digest(
            (folder / "runtime.json").read_bytes()
        ):
            raise ValueError("Native proof is stale for this runtime delivery")
        if (
            report.get("character_sha256") != selected["base_sha"]
            or report.get("base_manifest_sha256") != selected["manifest_sha"]
        ):
            raise ValueError("Native proof targets another base")
        native = report.get("native_base", {})
        if native.get("character_sha256") != selected["base_sha"]:
            raise ValueError("Live native proof targets another base")
        for key in (
            "passed",
            "native_triangle_corners_bit_exact",
            "native_rest_and_inverse_bind_zero_delta",
            "head_owner_verified",
        ):
            if native.get(key) is not True:
                raise ValueError(
                    "Actual imported geometry/rest/UV2 proof failed: " + key
                )
        if (
            native.get("native_meshes"),
            native.get("native_bones"),
            native.get("triangles"),
        ) != (6, 18, 17512):
            raise ValueError("Native proof is not the unequipped six-region body")
        if (
            native.get("torso_uv2_unique", 0) < 16
            or native.get("serial_zone_vertices", 0) <= 0
        ):
            raise ValueError("Live UV2 support is missing")
        if (
            report.get("source_free_pck") is not True
            or report.get("raw_glb_available") is not False
            or report.get("raw_texture_sources_available") is not False
        ):
            raise ValueError("A source-free compiled PCK was not proved")
        for key, mode, route in (
            ("raw_torso", "raw", "raw-png-sha-and-pixels"),
            ("runtime_torso", "pck", "compiled-remap-pixels"),
        ):
            torso = report.get(key, {})
            if torso.get("passed") is not True or torso.get("mode") != mode:
                raise ValueError("Actual torso application failed: " + key)
            if torso.get("selection_policy") != SEMANTICS["body_selection"]:
                raise ValueError("Native selection policy changed")
            if (
                torso.get("generation_owner") != "caller"
                or torso.get("body_seed_owner") != "caller"
            ):
                raise ValueError("Native application allocated consumer state")
            if (
                torso.get("external_processes") is not False
                or torso.get("gpu_rendering_qualified") is not False
                or torso.get("consumer_admission") is not False
            ):
                raise ValueError("Native runtime scope changed")
            if torso.get("raw_glb_available") is not (mode == "raw"):
                raise ValueError("Native source visibility differs from mode")
            routes = torso.get("texture_routes", {})
            if len(routes) != 4 or set(routes.values()) != {route}:
                raise ValueError("Four actual texture loading routes are required")
            uv2 = torso.get("uv2_qualification", {})
            if (
                uv2.get("ok") is not True
                or uv2.get("actual_chest_covered") is not True
                or uv2.get("vertices") != manifest["torso_uv2"]["runtime_vertices"]
            ):
                raise ValueError("Real runtime torso UV2 qualification failed")
            if (
                uv2.get("max_uv_error", 1) > 1e-4
                or uv2.get("max_weight_sum_error", 1) > 1e-4
            ):
                raise ValueError("Native UV2 projection exceeds its declared tolerance")
            checks = torso.get("checks", [])
            if torso.get("check_count") != len(checks) or len(checks) < 100:
                raise ValueError("Torso runtime checks are missing")
        if selected["require_region_tags"]:
            if report.get("pack_id") != selected["pack_id"]:
                raise ValueError("Native proof targets another producer version")
            if (
                native.get("native_region_tags_verified") is not True
                or native.get("native_region_tag_count") != 12
            ):
                raise ValueError(
                    "Native proof did not verify both tags on every region node"
                )
        negatives = report.get("negative_controls", [])
        if len(negatives) != len(set(negatives)) or set(negatives) != negative_controls(
            selected["pack_id"]
        ):
            raise ValueError("Native negative controls are incomplete")
        if (
            report.get("verification_status") != "unknown"
            or report.get("consumer_admission") is not False
        ):
            raise ValueError("Native proof cannot qualify consumer art or physics")
    return runtime
