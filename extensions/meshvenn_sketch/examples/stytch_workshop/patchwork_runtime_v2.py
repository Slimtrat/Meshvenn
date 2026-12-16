"""Add public native region identity tags to the immutable runtime V1 base.

This extension uses the existing modular-character v1 envelope. Only two node
extras per declared region are added; the complete GLB BIN and other JSON values
remain unchanged. No consumer implementation is included or required.
"""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

if __package__:
    from . import patchwork_runtime as legacy
else:
    import patchwork_runtime as legacy

ROOT = legacy.ROOT
PACK_ID = "stytch-patchwork-runtime-v2"
PARENT_BASE_SHA = "725100edc88a1b63276595e6e3f0b407b965deeff3d42ce111cf6a828a337c52"
PARENT_MANIFEST_SHA = "b25232901dd6d317f2c755b049397ed0451507f6f224c15f9ac07d5b41996dba"
PARENT_PUBLICATION_COMMIT = "b8998d35c0c78fe6d54f73868d2c99e19713ffd1"
PARENT = ROOT / "example/v2/modules/StytchPatchworkRuntimeV1"
REGION_ID = "meshvenn_region_id"
REGION_ROLE = "meshvenn_region_role"
# Filled from the deterministic metadata-only derivation, never from test receipts.
BASE_SHA = "2119c6100ac3e591b47163b87cb61d4a53cbc35712b03ce7ce55609f1604bcbb"
MANIFEST_SHA = "f93929484e7f7cc75b669db6f09acded9ed71031131dea8ad7643156b32aff37"


def manifest_bytes(manifest):
    return (json.dumps(manifest, indent=2, allow_nan=False) + "\n").encode("utf-8")


def _with_identity_tags(document):
    result = deepcopy(document)
    envelope = legacy.validate_contract(result)
    for region in envelope["spec"]["regions"]:
        index = envelope["bindings"]["region_nodes"][region["id"]]
        node = result["nodes"][index]
        extras = node.setdefault("extras", {})
        if not isinstance(extras, dict):
            raise ValueError("Native region extras must be an object")
        extras[REGION_ID] = region["id"]
        extras[REGION_ROLE] = region["role"]
    return result


def validate_native_contract(document):
    """Validate the public v1 contract plus resolved per-node identity metadata."""
    envelope = legacy.validate_contract(document)
    spec, bindings = envelope["spec"], envelope["bindings"]
    parsed = legacy.ModularCharacterSpec.from_dict(spec)
    if spec.get("capabilities") != parsed.capabilities:
        raise ValueError("Explicit capabilities must match actual native sockets/regions")
    if len(document["meshes"]) != len(spec["regions"]):
        raise ValueError("Native contract requires one exported mesh per declared region")
    owner_indices = set(bindings["region_nodes"].values())
    for region in spec["regions"]:
        node = document["nodes"][bindings["region_nodes"][region["id"]]]
        extras = node.get("extras")
        if not isinstance(extras, dict) or extras.get(REGION_ID) != region["id"]:
            raise ValueError("Missing or mismatched native meshvenn_region_id: " + region["id"])
        if extras.get(REGION_ROLE) != region["role"]:
            raise ValueError("Missing or mismatched native meshvenn_region_role: " + region["id"])
    for index, node in enumerate(document["nodes"]):
        extras = node.get("extras", {})
        if isinstance(extras, dict) and (REGION_ID in extras or REGION_ROLE in extras) and index not in owner_indices:
            raise ValueError("Native region identity tags occur outside their declared owner node")
    return envelope


def prove_metadata_only(parent_document, parent_binary, document, binary):
    """Reject every binary change and every JSON change outside the twelve tags."""
    if binary != parent_binary:
        raise ValueError("Metadata-only derivation changed the complete parent BIN")
    validate_native_contract(document)
    if document != _with_identity_tags(parent_document):
        raise ValueError("GLB JSON changed outside the twelve native region identity tags")
    bindings = document["asset"]["extras"][legacy.KEY]["bindings"]
    paths = [f"/nodes/{index}/extras/{tag}"
             for index in bindings["region_nodes"].values() for tag in (REGION_ID, REGION_ROLE)]
    return dict(
        route="native-region-node-identity-metadata-only",
        tagged_region_nodes=len(bindings["region_nodes"]), added_identity_tags=len(paths),
        allowed_json_changes=paths, complete_bin_bytes=len(binary), complete_bin_sha256=legacy.digest(binary),
        complete_bin_byte_identical=True, all_other_json_values_identical=True,
        geometry_normals_uv0_uv2_joints_weights_ibm_identical=True,
        native_skin_nodes_and_transforms_identical=True,
        existing_node_extras_preserved=True,
    )


def construct():
    """Derive V2 from pinned public V1 bytes and independently regenerate V1."""
    if legacy.digest(PARENT / "character.glb") != PARENT_BASE_SHA:
        raise ValueError("Pinned parent runtime V1 GLB SHA256 differs")
    if legacy.digest(PARENT / "manifest.json") != PARENT_MANIFEST_SHA:
        raise ValueError("Pinned parent runtime V1 manifest SHA256 differs")
    parent_artifact, parent_manifest = legacy.construct()
    if legacy.digest(parent_artifact) != PARENT_BASE_SHA or legacy.digest(manifest_bytes(parent_manifest)) != PARENT_MANIFEST_SHA:
        raise ValueError("Legacy construction no longer reproduces the immutable public parent")
    parent_document, binary = legacy.read_glb(PARENT / "character.glb")
    document = _with_identity_tags(parent_document)
    proof = prove_metadata_only(parent_document, binary, document, binary)
    artifact = legacy.encode_glb(document, binary)
    manifest = deepcopy(parent_manifest)
    manifest["pack_id"] = PACK_ID
    manifest["artifact"].update(sha256=legacy.digest(artifact), byte_length=len(artifact))
    manifest["provenance"].update(
        route="runtime-v1-source-only-native-region-identity-metadata",
        parent_runtime=dict(file="../StytchPatchworkRuntimeV1/character.glb", sha256=PARENT_BASE_SHA),
        parent_manifest=dict(file="../StytchPatchworkRuntimeV1/manifest.json", sha256=PARENT_MANIFEST_SHA),
        parent_publication_commit=PARENT_PUBLICATION_COMMIT,
        metadata_only=proof,
    )
    manifest["scope"] = (
        "Producer runtime V2 adds only native region ID/role node extras to public V1; "
        "the complete BIN including UV2, native skin and geometry are unchanged. "
        "No generation allocation, seed policy, gameplay, collision proxies, physics or consumer qualification."
    )
    return artifact, manifest


def build(output):
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError("Choose a fresh runtime V2 base output directory")
    artifact, manifest = construct()
    output.mkdir(parents=True)
    (output / "character.glb").write_bytes(artifact)
    (output / "manifest.json").write_bytes(manifest_bytes(manifest))
    verify(output)
    return manifest


def verify(folder):
    """Read and derive actual bytes again; V1 cannot satisfy this V2 profile."""
    folder = Path(folder)
    raw_manifest = (folder / "manifest.json").read_bytes()
    manifest = json.loads(raw_manifest)
    if manifest.get("pack_id") != PACK_ID:
        raise ValueError("An explicit runtime V2 profile is required")
    if manifest.get("artifact", {}).get("file") != "character.glb":
        raise ValueError("Runtime V2 artifact must be exactly character.glb")
    raw = (folder / "character.glb").read_bytes()
    if legacy.digest(raw) != manifest["artifact"].get("sha256") or len(raw) != manifest["artifact"].get("byte_length"):
        raise ValueError("Runtime V2 artifact SHA256 differs")
    document, binary = legacy.read_glb(folder / "character.glb")
    validate_native_contract(document)
    parent_document, parent_binary = legacy.read_glb(PARENT / "character.glb")
    prove_metadata_only(parent_document, parent_binary, document, binary)
    expected, expected_manifest = construct()
    if raw != expected or manifest != expected_manifest:
        raise ValueError("Runtime V2 bytes/manifest differ from the pinned metadata-only derivation")
    if BASE_SHA and legacy.digest(raw) != BASE_SHA:
        raise ValueError("Runtime V2 artifact differs from its immutable identity")
    if MANIFEST_SHA and legacy.digest(raw_manifest) != MANIFEST_SHA:
        raise ValueError("Runtime V2 manifest differs from its immutable byte identity")
    return manifest
