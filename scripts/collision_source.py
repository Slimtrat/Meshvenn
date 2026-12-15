"""Repository GLB/source adapter for the independent collision library.

No change to the engine, original GLB, source blend, rig or skin is performed.
"""

from pathlib import Path
import hashlib
import importlib.util
import json
import struct
import sys

import numpy as np
from mathutils import Matrix, Quaternion, Vector

ROOT = Path(__file__).resolve().parents[1]
for path in (
    ROOT,
    ROOT.parent,
    ROOT / "packages/meshvenn_collision/src",
    ROOT / "packages/meshvenn_humanoid/src",
):
    sys.path.insert(0, str(path))
from meshvenn_collision import SourceSnapshot, canonical_bytes, digest
from scripts.cloth_replay_math import AXES

ASSET_SHA = "58bb85ca53f4bc437b7eb62777ea2d25aeb84aee7b46c4a53f837a507f89849b"
BLEND_SHA = "c02f6e29fc215366f891e75f4179e519aeaaa665f5b4feac6c7a41d8d237ae33"
BONE_REGIONS = {
    "pelvis": "body-core",
    "spine": "body-core",
    "chest": "body-core",
    "neck": "body-core",
    "head": "body-core",
}
for suffix, side in (("L", "left"), ("R", "right")):
    BONE_REGIONS.update(
        {
            f"{name}.{suffix}": f"{side}-{role}"
            for role, names in (
                ("arm", ("upper_arm", "forearm", "hand")),
                ("leg", ("thigh", "shin", "foot")),
            )
            for name in names
        }
    )
POLICY = {
    "max_rest_owned_vertex_gap_m": 0.001,
    "max_rest_hull_excess_m": 0.04,
    "max_transport_error_m": 2e-6,
    "max_convex_vertices": 256,
    "max_support_planes": 130,
    "adaptive_support_gap_target_m": 0.015,
    "bent_coverage_is_diagnostic": True,
    "scope": "Geometric producer fit only; consumer strict contacts, inertia, joints and gameplay remain separate",
}


def reader():
    spec = importlib.util.spec_from_file_location(
        "collision_glb_reader", ROOT / "implementations/glb_export/modular_gltf.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def transform(node):
    if "matrix" in node:
        return Matrix(np.array(node["matrix"]).reshape(4, 4).T.tolist())
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    return Matrix.LocRotScale(
        Vector(node.get("translation", (0, 0, 0))),
        Quaternion((w, x, y, z)),
        Vector(node.get("scale", (1, 1, 1))),
    )


def read_fixture(fixture):
    fixture = Path(fixture)
    r = reader()
    g, binary = r.read_glb(fixture / "character.glb")
    if digest(fixture / "character.glb") != ASSET_SHA or len(g["skins"]) != 1:
        raise ValueError(
            "Only the exact selected native doll is supported by this authoring profile"
        )
    skin = g["skins"][0]
    names = [g["nodes"][i]["name"] for i in skin["joints"]]
    indices = {n: i for i, n in enumerate(names)}
    parents = {
        child: i
        for i, node in enumerate(g["nodes"])
        for child in node.get("children", [])
    }
    local, world, parent_indices = [], [], []
    h = hashlib.sha256()
    for node_index, name in zip(skin["joints"], names):
        node = g["nodes"][node_index]
        parent = indices.get(g["nodes"][parents[node_index]]["name"], -1)
        if parent >= len(local):
            raise ValueError("Native joints must be parent ordered")
        parent_indices.append(parent)
        m = transform(node)
        local.append(m)
        world.append(world[parent] @ m if parent >= 0 else m)
        encoded = name.encode("utf-8")
        h.update(struct.pack("<I", len(encoded)) + encoded + struct.pack("<i", parent))
        if "matrix" in node:
            h.update(b"M" + struct.pack("<16f", *node["matrix"]))
        else:
            h.update(
                b"T"
                + struct.pack(
                    "<10f",
                    *node.get("translation", (0, 0, 0)),
                    *node.get("rotation", (0, 0, 0, 1)),
                    *node.get("scale", (1, 1, 1)),
                )
            )
    ib_rows = r.read_accessor(g, binary, skin["inverseBindMatrices"])
    for row in ib_rows:
        h.update(struct.pack("<16f", *row))
    spec = g["asset"]["extras"]["meshvenn_modular_character"]["spec"]
    if set(names) != {"root", *BONE_REGIONS}:
        raise ValueError("Native bone profile changed")
    identity = {
        "asset_sha256": ASSET_SHA,
        "rig_id": spec["rig_id"],
        "rig_version": spec["rig_version"],
        "normalization": spec["coordinates"]["normalization"],
        "joint_rest_sha256": h.hexdigest(),
    }
    scale = identity["normalization"]["scale"]
    ancestor = parents[skin["joints"][0]]
    expected_scale = np.diag((scale, scale, scale, 1))
    if not np.allclose(
        np.array(transform(g["nodes"][ancestor])), expected_scale, atol=1e-8, rtol=0
    ):
        raise ValueError(
            "Source normalization ancestor differs from its explicit declaration"
        )
    snapshot = SourceSnapshot(identity, dict(BONE_REGIONS), ("root",), ("neck",))
    node_regions = {r["node_name"]: r["id"] for r in spec["regions"]}
    arrays, triangles, regions, offset = {}, [], [], 0
    for node in g["nodes"]:
        if "mesh" not in node:
            continue
        if node["name"] not in node_regions or not np.allclose(
            np.array(transform(node)), np.eye(4), atol=1e-7
        ):
            raise ValueError("Undeclared or transformed source region")
        if parents[g["nodes"].index(node)] != ancestor:
            raise ValueError("Mesh/skeleton normalization ancestors differ")
        for primitive in g["meshes"][node["mesh"]]["primitives"]:
            decoded = {
                k: np.array(r.read_accessor(g, binary, v))
                for k, v in primitive["attributes"].items()
            }
            for key, rows in decoded.items():
                arrays.setdefault(key, []).extend(rows)
            ts = np.array(r.read_accessor(g, binary, primitive["indices"])).reshape(
                -1, 3
            )
            triangles.extend(ts + offset)
            regions.extend([node_regions[node["name"]]] * len(ts))
            offset += len(decoded["POSITION"])
    return {
        "snapshot": snapshot,
        "names": names,
        "indices": indices,
        "local": local,
        "world": world,
        "parents": parent_indices,
        "spec": spec,
        "ib": np.array(ib_rows).reshape(-1, 4, 4).transpose(0, 2, 1),
        "arrays": {k: np.array(v) for k, v in arrays.items()},
        "triangles": np.array(triangles),
        "regions": regions,
    }


def source_mesh(fixture, raw):
    from meshvenn_humanoid.blender import source
    from scripts.audit_cloth_replay import rest_correspondence

    if digest(Path(fixture) / "source.blend") != BLEND_SHA:
        raise ValueError("Frozen Blender source changed")
    declared = json.loads((Path(fixture) / "authoring.json").read_text("utf-8"))[
        "ownership"
    ]
    if len(declared) != 1:
        raise ValueError("Select one explicitly source-owned surface")
    mesh, rig = source.load(Path(fixture) / "source.blend", next(iter(declared)))
    a = raw["arrays"]
    mapping, _ = rest_correspondence(
        mesh,
        a["POSITION"],
        a["JOINTS_0"].astype(int),
        a["WEIGHTS_0"],
        raw["names"],
        raw["triangles"],
    )
    expected = np.array(raw["world"])
    scale = raw["snapshot"].identity["normalization"]["scale"]
    unscale = np.diag((1 / scale, 1 / scale, 1 / scale, 1))
    observed = np.array(
        [
            unscale @ AXES @ np.array(rig.matrix_world @ rig.data.bones[n].matrix_local)
            for n in raw["names"]
        ]
    )
    error = np.max(abs(expected - observed), axis=(1, 2))
    if np.max(error) > 2e-5:
        raise ValueError(
            "Native source/GLB joint frames differ: "
            + str(dict(zip(raw["names"], error.tolist())))
        )
    return mesh, rig, mapping


def dump(path, value):
    Path(path).write_bytes(canonical_bytes(value))


def offset_matrix(values):
    return Matrix(np.vstack((np.array(values).reshape(4, 3).T, (0, 0, 0, 1))).tolist())
