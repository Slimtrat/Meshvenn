"""Publish the exact six-region B289 body with the native modular v1 contract.

Only metadata and append-only UV2 seams are added. Existing BIN bytes remain a
prefix; non-UV2 torso attributes are copied bit-for-bit at every triangle corner.
This authoring helper does not allocate generations or infer consumer admission.
"""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from core.modular_character import ModularCharacterSpec

_reader_spec = importlib.util.spec_from_file_location(
    "meshvenn_runtime_glb_reader", ROOT / "implementations/glb_export/modular_gltf.py"
)
_reader = importlib.util.module_from_spec(_reader_spec)
_reader_spec.loader.exec_module(_reader)
read_glb = _reader.read_glb
read_accessor = _reader.read_accessor

REFERENCE_SHA = "b289301e810e1cd0ea120be8515cf53ead6d27f1a80ca15601453ad5ad1e7dbf"
SOURCE_SHA = "47bcd4a8d9965584d8fca38399a2e680b6277522061c5dce7f11743b991757f0"
PARTITION_SHA = "0e7ad0bbe3eb53591e992c1e446db2ec5f4c80bf27e8bcfffdd2a5408b3c6a2e"
PACK_ID = "stytch-patchwork-runtime-v1"
LAYOUT_ID = "meshvenn-torso-front-serial-v1"
KEY = "meshvenn_modular_character"
REGIONS = {
    "body-core": "Cloth_body_core", "head": "Cloth_head",
    "left-arm": "Cloth_left_arm", "right-arm": "Cloth_right_arm",
    "left-leg": "Cloth_left_leg", "right-leg": "Cloth_right_leg",
}
NATIVE_NAMES = (
    "root", "pelvis", "spine", "chest", "neck", "head",
    "upper_arm.L", "forearm.L", "hand.L", "upper_arm.R", "forearm.R", "hand.R",
    "thigh.L", "shin.L", "foot.L", "thigh.R", "shin.R", "foot.R",
)
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
_SIZE = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}
REFERENCE = ROOT / "example/v2/modules/StytchPatchworkLibraryV1/reference-preview.glb"
SOURCE = ROOT / "example/v2/modular/StytchDummyClothJoints/character.glb"
PARTITION = ROOT / "example/v2/modules/StytchPatchworkLibraryV1/reference-partition.json"


def digest(value):
    return hashlib.sha256(value if isinstance(value, bytes) else Path(value).read_bytes()).hexdigest()


def canonical(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def encode_glb(document, binary):
    encoded = canonical(document)
    encoded += b" " * (-len(encoded) % 4)
    binary = bytes(binary) + b"\0" * (-len(binary) % 4)
    body = struct.pack("<II", len(encoded), 0x4E4F534A) + encoded
    body += struct.pack("<II", len(binary), 0x004E4942) + binary
    return struct.pack("<4sII", b"glTF", 2, len(body) + 12) + body


def _pinned(path, sha, label):
    if digest(path) != sha:
        raise ValueError(f"Pinned {label} SHA256 differs")
    return Path(path)


def _identity():
    return [[float(i == j) for j in range(4)] for i in range(4)]


def _multiply(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def _apply(matrix, value, point=True):
    v = tuple(value) + (float(point),)
    return tuple(sum(matrix[i][j] * v[j] for j in range(4)) for i in range(3))


def _transform(node):
    if "matrix" in node:
        return [[node["matrix"][4*j+i] for j in range(4)] for i in range(4)]
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    r = [[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w), 0],
         [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w), 0],
         [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y), 0], [0, 0, 0, 1]]
    scale = node.get("scale", (1, 1, 1))
    for i in range(3):
        for j in range(3):
            r[i][j] *= scale[j]
        r[i][3] = node.get("translation", (0, 0, 0))[i]
    return r


def worlds(document):
    nodes = document["nodes"]
    parents = {}
    for i, node in enumerate(nodes):
        for child in node.get("children", []):
            if child in parents:
                raise ValueError("Node has multiple parents")
            parents[child] = i
    cache = {}
    visiting = set()
    def visit(i):
        if i not in cache:
            if i in visiting:
                raise ValueError("Cyclic scene hierarchy")
            visiting.add(i)
            cache[i] = _multiply(visit(parents[i]), _transform(nodes[i])) if i in parents else _transform(nodes[i])
            visiting.remove(i)
        return cache[i]
    return [visit(i) for i in range(len(nodes))]


def _rows(document, binary, index):
    """Return encoded component bytes without numeric conversion or normalization."""
    read_accessor(document, binary, index)  # independently enforce bounds and finite numbers
    a = document["accessors"][index]
    view = document["bufferViews"][a["bufferView"]]
    width = _WIDTH[a["type"]] * _SIZE[a["componentType"]]
    stride = view.get("byteStride", width)
    start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
    return [binary[start+i*stride:start+i*stride+width] for i in range(a["count"])]


def rest_positions(document, binary, node_index):
    node = document["nodes"][node_index]
    skin = document["skins"][node["skin"]]
    matrices = worlds(document)
    inverse = read_accessor(document, binary, skin["inverseBindMatrices"])
    palette = [_multiply(matrices[j], [[m[4*c+r] for c in range(4)] for r in range(4)])
               for j, m in zip(skin["joints"], inverse)]
    result = []
    for primitive in document["meshes"][node["mesh"]]["primitives"]:
        attrs = primitive["attributes"]
        points = read_accessor(document, binary, attrs["POSITION"])
        joints = read_accessor(document, binary, attrs["JOINTS_0"])
        weights = read_accessor(document, binary, attrs["WEIGHTS_0"])
        current = []
        for p, js, ws in zip(points, joints, weights):
            if not math.isclose(sum(ws), 1, abs_tol=1e-5):
                raise ValueError("Native weights are not normalized")
            if any(type(j) is not int or not 0 <= j < len(palette) for j in js):
                raise ValueError("Native joint index outside the skin")
            moved = [_apply(palette[j], p) for j in js]
            current.append(tuple(sum(w*q[c] for w, q in zip(ws, moved)) for c in range(3)))
        result.append(current)
    return result


def _front(points):
    a, b, c = points
    u = [b[i]-a[i] for i in range(3)]
    v = [c[i]-a[i] for i in range(3)]
    n = (u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0])
    length = math.sqrt(sum(x*x for x in n))
    if length <= 1e-14:
        raise ValueError("Degenerate native torso triangle")
    return n[2] / length > 0.25


def _contains(point, triangle):
    a, b, c = triangle
    cross = lambda x, y: x[0]*y[1]-x[1]*y[0]
    sub = lambda x, y: (x[0]-y[0], x[1]-y[1])
    area = cross(sub(b, a), sub(c, a))
    if abs(area) < 1e-12:
        return False
    s = cross(sub(point, a), sub(c, a)) / area
    t = cross(sub(b, a), sub(point, a)) / area
    return min(s, t, 1-s-t) >= -1e-6


def resolve_contract(document, spec):
    """Resolve every binding against these GLB nodes, never reuse 47BC indices."""
    spec = ModularCharacterSpec.from_dict(spec).to_dict()
    nodes = document["nodes"]
    if len(document.get("skins", [])) != 1:
        raise ValueError("Exactly one native skin required")
    skin = document["skins"][0]
    joints = skin["joints"]
    names = {nodes[i]["name"]: i for i in joints}
    if len(names) != len(joints) or tuple(names) != NATIVE_NAMES:
        raise ValueError("Exact original 18 native names/order required")
    regions = {}
    meshes = set()
    for region in spec["regions"]:
        matches = [i for i, n in enumerate(nodes) if n.get("name") == region["node_name"]]
        if len(matches) != 1:
            raise ValueError("Missing or ambiguous native region " + region["id"])
        index = matches[0]
        node = nodes[index]
        if node.get("skin") != 0 or "mesh" not in node or node["mesh"] in meshes:
            raise ValueError("Regions must own unique skinned meshes")
        meshes.add(node["mesh"])
        regions[region["id"]] = index
    if set(regions) != set(REGIONS) or len(meshes) != 6:
        raise ValueError("Exactly six native regions required")
    if {i for i, n in enumerate(nodes) if "mesh" in n} != set(regions.values()):
        raise ValueError("Native meshes must have exactly one region owner")
    bindings = dict(region_nodes=regions, skin=0, joint_nodes=names, sockets={})
    for socket in spec["sockets"]:
        bindings["sockets"][socket["id"]] = dict(
            parent_joint_node=names[socket["parent_bone"]],
            owner_region_node=regions[socket["region_id"]],
        )
    return {"spec": spec, "bindings": bindings}


def _inputs(reference=REFERENCE, source=SOURCE, partition=PARTITION):
    reference = _pinned(reference, REFERENCE_SHA, "B289 reference")
    source = _pinned(source, SOURCE_SHA, "47BC source")
    partition = _pinned(partition, PARTITION_SHA, "head partition")
    original, oldbin = read_glb(source)
    document, binary = read_glb(reference)
    part = json.loads(partition.read_bytes())
    spec = deepcopy(original["asset"]["extras"][KEY]["spec"])
    if part["source_face_count"] != 17512 or part["original_source_modified"] is not False:
        raise ValueError("Invalid source partition identity")
    ownership = spec["ownership"]["MeshvennScan"]
    selected = part["head_face_indices"]
    if len(selected) != len(set(selected)) or len(selected) != 1134:
        raise ValueError("Invalid head source-face coverage")
    for index in selected:
        if type(index) is not int or not 0 <= index < len(ownership) or ownership[index] != "body-core":
            raise ValueError("Head partition crosses another native region")
        ownership[index] = "head"
    if digest(canonical(ownership)) != part["ownership_sha256"]:
        raise ValueError("Partition source ownership differs")
    spec["regions"].insert(1, dict(id="head", role="head", node_name="Cloth_head"))
    for socket in spec["sockets"]:
        if socket["id"] == "attach-head":
            socket["region_id"] = "head"
    parsed = ModularCharacterSpec.from_dict(spec)
    parsed.validate_against({"MeshvennScan": 17512}, NATIVE_NAMES, spec["rig_id"],
                           mesh_surface_hashes=spec["ownership_source_sha256"], rig_version=spec["rig_version"])
    # Native rest transforms and encoded IBMs must be precisely the 47BC values,
    # independently of the resolved numeric indices in the derived preview.
    oldskin, newskin = original["skins"][0], document["skins"][0]
    for old, new in zip(oldskin["joints"], newskin["joints"]):
        if original["nodes"][old] != document["nodes"][new]:
            raise ValueError("Native joint TRS/hierarchy changed")
    if _rows(original, oldbin, oldskin["inverseBindMatrices"]) != _rows(document, binary, newskin["inverseBindMatrices"]):
        raise ValueError("Native inverse-bind bytes changed")
    return document, binary, parsed.to_dict(), part


def _append(document, binary, rows, template):
    binary.extend(b"\0" * (-len(binary) % 4))
    offset = len(binary)
    binary.extend(b"".join(rows))
    view = len(document["bufferViews"])
    document["bufferViews"].append(dict(buffer=0, byteOffset=offset, byteLength=len(binary)-offset))
    accessor = {k: deepcopy(v) for k, v in template.items() if k not in ("bufferView", "byteOffset", "sparse")}
    accessor.update(bufferView=view, count=len(rows))
    index = len(document["accessors"])
    document["accessors"].append(accessor)
    return index


def add_torso_uv2(document, binary, contract):
    """Face-mask UV2 with seam splits; encoded original attributes copied exactly."""
    original = deepcopy(document)
    body_index = contract["bindings"]["region_nodes"]["body-core"]
    body = document["nodes"][body_index]
    rest = rest_positions(original, binary, body_index)
    spine = worlds(original)[contract["bindings"]["joint_nodes"]["spine"]]
    cx, cy = spine[0][3], 1.245
    output = bytearray(binary)
    totals = Counter()
    primitives = []
    projected_triangles = []
    for primitive_index, primitive in enumerate(document["meshes"][body["mesh"]]["primitives"]):
        if primitive.get("mode", 4) != 4 or primitive.get("targets"):
            raise ValueError("Torso UV2 requires indexed triangles without morph targets")
        attrs = primitive["attributes"]
        if "TEXCOORD_1" in attrs:
            raise ValueError("Native torso already has UV2")
        original_indices = [v[0] for v in read_accessor(original, binary, primitive["indices"])]
        if len(original_indices) % 3:
            raise ValueError("Incomplete native torso triangles")
        points = rest[primitive_index]
        remap, mapping, indices, uv2 = {}, [], [], []
        for start in range(0, len(original_indices), 3):
            tri = original_indices[start:start+3]
            front = _front([points[i] for i in tri])
            totals["front_triangles" if front else "masked_triangles"] += 1
            projected = []
            for i in tri:
                key = (i, front)
                if key not in remap:
                    remap[key] = len(mapping)
                    mapping.append(i)
                    p = points[i]
                    uv2.append((0.5+(p[0]-cx)/0.16, 0.5-(p[1]-cy)/0.054) if front else (2.0, 2.0))
                indices.append(remap[key])
                projected.append(uv2[remap[key]])
            if front:
                projected_triangles.append(projected)
        if set(mapping) != set(range(len(points))):
            raise ValueError("Unreferenced native torso vertices cannot be silently removed")
        # Every old attribute is a byte-for-byte gather, with its component type,
        # normalization, min/max and every original per-corner value unchanged.
        newattrs = {}
        for semantic, index in list(attrs.items()):
            rows = _rows(original, binary, index)
            if len(rows) != len(points):
                raise ValueError("Native torso attribute count mismatch")
            newattrs[semantic] = _append(document, output, [rows[i] for i in mapping], original["accessors"][index])
        uvindex = _append(document, output, [struct.pack("<2f", *uv) for uv in uv2], dict(componentType=5126, type="VEC2"))
        newattrs["TEXCOORD_1"] = uvindex
        primitive["attributes"] = newattrs
        primitive["indices"] = _append(document, output, [struct.pack("<I", i) for i in indices], dict(componentType=5125, type="SCALAR"))
        totals["source_vertices"] += len(points)
        totals["runtime_vertices"] += len(mapping)
        primitives.append(dict(primitive=primitive_index, uv2_accessor=uvindex, source_vertices=len(points), runtime_vertices=len(mapping)))
    samples = [(i/8, j/4) for j in range(5) for i in range(9)]
    coverage = sum(any(_contains(p, tri) for tri in projected_triangles) for p in samples)
    if coverage != len(samples):
        raise ValueError(f"Chest badge rectangle lacks native surface support: {coverage}/45")
    document["buffers"][0]["byteLength"] = len(output)
    record = dict(layout_id=LAYOUT_ID, region_id="body-core", node_name="Cloth_body_core",
                  semantic="TEXCOORD_1", coordinate_space="glTF-skinned-world-rest",
                  torso_node="Cloth_body_core", spine_x_m=cx, front_normal_z_min=0.25, normalization="inherit-once",
                  center_x_m=cx, center_y_m=cy, width_m=0.16, height_m=0.054,
                  front_face_normal_z_min=0.25, v_origin="top", outside_uv=[2.0, 2.0],
                  masking="whole-triangle-face-normal; duplicated only UV2 mask seam vertices",
                  primitives=primitives, **totals, seam_vertex_increase=totals["runtime_vertices"]-totals["source_vertices"],
                  chest_coverage_samples=coverage, chest_coverage_grid=[9, 5], badge_text=None,
                  runtime_badge_required=True, vertex_identity_preserved=False,
                  original_bin_prefix_preserved=True, triangle_corner_attributes_bit_exact=True)
    return bytes(output), record


def validate_contract(document):
    envelope = document.get("asset", {}).get("extras", {}).get(KEY)
    if not isinstance(envelope, dict) or set(envelope) != {"spec", "bindings"}:
        raise ValueError("Missing native modular v1 envelope")
    expected = resolve_contract(document, envelope["spec"])
    if expected != envelope:
        raise ValueError("Native bindings differ from actual GLB nodes")
    spec = envelope["spec"]
    if {r["id"]: r["node_name"] for r in spec["regions"]} != REGIONS:
        raise ValueError("Native six-region declaration changed")
    socket = next(s for s in spec["sockets"] if s["id"] == "attach-head")
    if socket["region_id"] != "head" or socket["parent_bone"] != "head":
        raise ValueError("Head socket must be owned by the explicit head region")
    counts = Counter(spec["ownership"]["MeshvennScan"])
    if sum(counts.values()) != 17512 or counts["head"] != 1134:
        raise ValueError("Incomplete native source-face ownership")
    for region, index in envelope["bindings"]["region_nodes"].items():
        mesh = document["meshes"][document["nodes"][index]["mesh"]]
        count = sum(document["accessors"][p["indices"]]["count"] // 3 for p in mesh["primitives"])
        if count != counts[region]:
            raise ValueError("Native region triangles differ from source ownership")
    return envelope


def payload_proof(source_document, source_binary, document, binary):
    nviews, naccessors = len(source_document["bufferViews"]), len(source_document["accessors"])
    if document["bufferViews"][:nviews] != source_document["bufferViews"] or document["accessors"][:naccessors] != source_document["accessors"]:
        raise ValueError("Original accessor/bufferView descriptors changed")
    if binary[:len(source_binary)] != source_binary:
        raise ValueError("Original BIN payload changed")
    oldmeshes = source_document["meshes"]
    corner_count = 0
    for oldmesh, mesh in zip(oldmeshes, document["meshes"]):
        for oldp, p in zip(oldmesh["primitives"], mesh["primitives"]):
            oldidx = [x[0] for x in read_accessor(source_document, source_binary, oldp["indices"])]
            idx = [x[0] for x in read_accessor(document, binary, p["indices"])]
            if len(oldidx) != len(idx):
                raise ValueError("Triangle index count changed")
            for semantic, accessor in oldp["attributes"].items():
                oldrows = _rows(source_document, source_binary, accessor)
                rows = _rows(document, binary, p["attributes"][semantic])
                if any(oldrows[a] != rows[b] for a, b in zip(oldidx, idx)):
                    raise ValueError("Native triangle-corner attribute changed: " + semantic)
            corner_count += len(idx)
    return dict(original_bin_bytes=len(source_binary), original_bin_sha256=digest(source_binary),
                original_buffer_views=nviews, original_accessors=naccessors,
                original_descriptors_unchanged=True, original_bin_prefix_preserved=True,
                triangle_corner_count=corner_count, triangle_corner_attributes_bit_exact=True,
                vertex_indices_preserved=False, topology_triangles_preserved=True,
                native_joint_trs_and_ibm_bit_exact=True)


def construct(reference=REFERENCE, source=SOURCE, partition=PARTITION):
    original, original_bin, spec, part = _inputs(reference, source, partition)
    document = deepcopy(original)
    contract = resolve_contract(document, spec)
    document["asset"].setdefault("extras", {})[KEY] = contract
    binary, uv2 = add_torso_uv2(document, original_bin, contract)
    validate_contract(document)
    proof = payload_proof(original, original_bin, document, binary)
    artifact = encode_glb(document, binary)
    manifest = dict(
        schema_version=1, pack_id=PACK_ID,
        artifact=dict(file="character.glb", sha256=digest(artifact), byte_length=len(artifact),
                      triangles=17512, native_bones=18, mesh_regions=6, skins=1),
        contract=contract, torso_uv2=uv2,
        provenance=dict(
            reference_preview=dict(file="../StytchPatchworkLibraryV1/reference-preview.glb", sha256=REFERENCE_SHA),
            source_character=dict(file="../../modular/StytchDummyClothJoints/character.glb", sha256=SOURCE_SHA),
            source_partition=dict(file="../StytchPatchworkLibraryV1/reference-partition.json", sha256=PARTITION_SHA),
            route="exact-B289-partition-with-native-v1-metadata-and-append-only-UV2-seams",
            source_face_count=part["source_face_count"], source_payload=proof,
            normalization="inherit-once; source meters/Y-up/+Z-forward; native scale remains 1",
        ),
        base_kind="unequipped-native-six-region-body", baked_generation_number=None,
        original_source_modified=False, consumer_admission=False, consumer_default=False,
        physical_contact_qualified=False, visual_acceptance=False, verification_status="unknown",
        rights_scope="No new or transferred rights; retain original asset-specific publication provenance",
        scope="Producer runtime base only; no generation allocation, seed policy, gameplay, collision proxies, physics or consumer qualification",
    )
    return artifact, manifest


def build(output, *, reference=REFERENCE, source=SOURCE, partition=PARTITION):
    """Create a fresh immutable base directory; all production inputs are SHA pinned."""
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError("Choose a fresh runtime-base output directory")
    artifact, manifest = construct(reference, source, partition)
    output.mkdir(parents=True)
    (output / "character.glb").write_bytes(artifact)
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, allow_nan=False)+"\n", encoding="utf-8", newline="\n")
    verify(output, reference=reference, source=source, partition=partition)
    return manifest


def verify(folder, *, reference=REFERENCE, source=SOURCE, partition=PARTITION):
    """Rehash actual bytes and rebuild expected output, never trust old proof flags."""
    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_bytes())
    record = manifest.get("artifact", {})
    if record.get("file") != "character.glb":
        raise ValueError("Runtime artifact must be exactly character.glb")
    raw = (folder / "character.glb").read_bytes()
    if digest(raw) != record.get("sha256") or len(raw) != record.get("byte_length"):
        raise ValueError("Runtime GLB artifact SHA256 differs")
    document, binary = read_glb(folder / "character.glb")
    validate_contract(document)
    expected, expected_manifest = construct(reference, source, partition)
    if raw != expected:
        raise ValueError("Runtime GLB differs from exact pinned production output")
    if manifest != expected_manifest:
        raise ValueError("Runtime manifest/contract/provenance differs from actual pinned bytes")
    return manifest
