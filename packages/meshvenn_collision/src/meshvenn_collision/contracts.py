"""Strict version-one wire contract, with an explicit source/ownership port."""

from copy import deepcopy
from dataclasses import dataclass
import re

from .geometry import convex, number, rigid, vector

CONTRACT = "meshvenn.bone-local-collision"
FRAME = {
    "space": "gltf-native-joint-local",
    "length_space": "native-rig-units",
    "matrix_layout": "basis-columns-then-origin-3x4",
    "normalization_applied": False,
}
ABSENCE = {
    "missing_region": "disable-owned-proxies",
    "broken_attached_region": "retain-owned-proxies",
}


def fields(value, names):
    if not isinstance(value, dict) or set(value) != set(names):
        raise ValueError("Unknown or missing contract fields: " + ", ".join(names))


def text(value):
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 128
        or any(ord(c) < 32 for c in value)
    ):
        raise ValueError("Require bounded nonempty text")


def sha256(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value):
        raise ValueError("Require lowercase SHA-256")


@dataclass(frozen=True)
class SourceSnapshot:
    """Source port: actual GLB identity plus explicit anatomical profile policy."""

    identity: dict
    bone_regions: dict
    excluded_bones: tuple[str, ...]
    helpers: tuple[str, ...]


def validate_shape(shape):
    if not isinstance(shape, dict):
        raise ValueError("Missing shape")
    kind = shape.get("kind")
    if kind == "convex":
        fields(shape, ("kind", "points"))
        return convex(shape["points"])
    if kind == "box":
        fields(shape, ("kind", "size"))
        if any(v <= 0 for v in vector(shape["size"])):
            raise ValueError("Box full dimensions must be positive")
    elif kind == "sphere":
        fields(shape, ("kind", "radius"))
        if number(shape["radius"]) <= 0:
            raise ValueError("Sphere radius must be positive")
    elif kind == "capsule":
        fields(shape, ("kind", "radius", "height"))
        if (
            number(shape["radius"]) <= 0
            or number(shape["height"]) < 2 * shape["radius"]
        ):
            raise ValueError("Capsule height includes both caps")
    else:
        raise ValueError("Unknown collision geometry")
    return {}


def validate_document(value, source):
    """Return a detached validated snapshot; consumers keep mass/solver authority."""
    if not isinstance(source, SourceSnapshot):
        raise TypeError("A source adapter snapshot is required")
    fields(
        value,
        (
            "contract",
            "version",
            "profile_id",
            "profile_version",
            "source",
            "frame",
            "absence_policy",
            "excluded_bones",
            "proxies",
            "authoring",
        ),
    )
    if (
        value["contract"] != CONTRACT
        or type(value["version"]) is not int
        or value["version"] != 1
    ):
        raise ValueError("Unsupported collision contract/version")
    text(value["profile_id"])
    if (
        type(value["profile_version"]) is not int
        or not 1 <= value["profile_version"] <= 65535
    ):
        raise ValueError("Invalid profile version")
    identity = value["source"]
    fields(
        identity,
        ("asset_sha256", "rig_id", "rig_version", "normalization", "joint_rest_sha256"),
    )
    sha256(identity["asset_sha256"])
    sha256(identity["joint_rest_sha256"])
    text(identity["rig_id"])
    if type(identity["rig_version"]) is not int or identity["rig_version"] < 1:
        raise ValueError("Invalid native rig version")
    norm = identity["normalization"]
    fields(norm, ("convention", "normalized_height", "target_height", "scale"))
    if (
        norm["convention"] != "meshvenn-height-v1"
        or type(norm["normalized_height"]) is not bool
        or number(norm["scale"]) <= 0
    ):
        raise ValueError("Invalid source normalization")
    if norm["normalized_height"]:
        if number(norm["target_height"]) <= 0:
            raise ValueError("Invalid target height")
    elif norm["target_height"] is not None or norm["scale"] != 1:
        raise ValueError("Disabled normalization must be null/one")
    if identity != source.identity:
        raise ValueError("Source identity, native rests or normalization mismatch")
    if (
        value["frame"] != FRAME
        or type(value["frame"].get("normalization_applied")) is not bool
    ):
        raise ValueError("Unsupported local axes/units or duplicate normalization")
    if value["absence_policy"] != ABSENCE:
        raise ValueError("Absent/broken anatomy must be explicit")
    if value["excluded_bones"] != list(source.excluded_bones):
        raise ValueError("Missing explicit non-simulated bone declarations")
    proxies = value["proxies"]
    if not isinstance(proxies, list) or not 1 <= len(proxies) <= 64:
        raise ValueError("Proxy count outside the supported budget")
    seen = set()
    for proxy in proxies:
        fields(proxy, ("bone", "region", "role", "bone_local_transform", "shape"))
        name = proxy["bone"]
        text(name)
        if name in seen or name not in source.bone_regions:
            raise ValueError("Duplicate/compound, unknown or excluded bone")
        seen.add(name)
        if proxy["region"] != source.bone_regions[name]:
            raise ValueError("Proxy escaped declared source anatomy")
        role = "non-contact-helper" if name in source.helpers else "surface"
        if proxy["role"] != role:
            raise ValueError(
                "Contact/helper participation disagrees with source declaration"
            )
        rigid(proxy["bone_local_transform"])
        validate_shape(proxy["shape"])
    if seen != set(source.bone_regions):
        raise ValueError("Missing source-owned body proxies")
    fields(
        value["authoring"], ("source_blend_sha256", "face_ownership_sha256", "recipe")
    )
    sha256(value["authoring"]["source_blend_sha256"])
    sha256(value["authoring"]["face_ownership_sha256"])
    text(value["authoring"]["recipe"])
    return deepcopy(value)


def select_present(document, source, present_regions):
    """Absent regions lose every owned proxy; attached broken regions stay present.

    The caller supplies presence, not function/damage or skin influences.
    """
    value = validate_document(document, source)
    present = set(present_regions)
    if not present <= set(source.bone_regions.values()):
        raise ValueError("Unknown anatomical region")
    return [proxy for proxy in value["proxies"] if proxy["region"] in present]
