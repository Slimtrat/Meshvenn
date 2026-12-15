"""Author a separate collision profile from immutable source-owned polygons."""

import argparse
import itertools
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.collision_source import (
    ASSET_SHA,
    BLEND_SHA,
    BONE_REGIONS,
    POLICY,
    AXES,
    read_fixture,
    source_mesh,
    dump,
)
from meshvenn_collision import canonical_bytes, digest, write_new
from meshvenn_collision.contracts import CONTRACT, FRAME, ABSENCE
from meshvenn_collision.geometry import convex
from scripts.author_stytch_doll import source_snapshot


def segment_distance(p, a, b):
    d = b - a
    t = np.clip(np.dot(p - a, d) / np.dot(d, d), 0, 1)
    return float(np.linalg.norm(p - a - t * d))


def fit_hull(points, direction_count, scale, adaptive_planes):
    """Bounded outer support planes using SciPy/Qhull in double precision."""
    from scipy.spatial import HalfspaceIntersection, ConvexHull

    center = points.mean(axis=0)
    points = points - center
    equations = []
    radius = 1 if direction_count == 26 else 2
    for xyz in itertools.product(range(-radius, radius + 1), repeat=3):
        if math.gcd(*xyz) != 1:
            continue
        n = np.array(xyz, dtype=float)
        n /= np.linalg.norm(n)
        d = float(np.max(points @ n)) + 1e-5
        equations.append((*n, -d))
    exact = ConvexHull(points)
    # Up to 130 support planes imply at most 256 vertices in a simple 3D
    # polytope. Source-hull planes cut measured excess without discarding skin.
    while True:
        intersections = HalfspaceIntersection(
            np.array(equations), np.zeros(3)
        ).intersections
        violations = intersections @ exact.equations[:, :3].T + exact.equations[:, 3]
        _, plane = np.unravel_index(np.argmax(violations), violations.shape)
        if np.max(violations) * scale <= POLICY["adaptive_support_gap_target_m"] or len(
            equations
        ) >= min(POLICY["max_support_planes"], direction_count + adaptive_planes):
            break
        n = exact.equations[plane, :3]
        equations.append((*n, -float(np.max(points @ n)) - 1e-5))
    # Redundant supporting planes may emit the same analytic corner several
    # times. Canonical native-unit rounding removes numerical duplicates.
    unique = {}
    for point in intersections:
        unique.setdefault(tuple(np.round(point, 9)), point)
    vertices = sorted(unique.values(), key=lambda point: tuple(point))
    shape = {"kind": "convex", "points": [v.tolist() for v in vertices]}
    convex(shape["points"])
    return center, shape


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--fixture",
        type=Path,
        default=ROOT / "example/v2/modular/StytchDollDistalChains",
    )
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--geometry-deps", type=Path)
    p.add_argument("--directions", type=int, choices=(26, 98), default=98)
    p.add_argument("--adaptive-planes", type=int, choices=(0, 32), default=32)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    if a.geometry_deps:
        sys.path.insert(0, str(a.geometry_deps.resolve(strict=True)))
    import scipy

    a.output.mkdir(parents=True, exist_ok=False)
    dump(a.output / "budget.json", POLICY)
    raw = read_fixture(a.fixture)
    mesh, rig, _ = source_mesh(a.fixture, raw)
    before = source_snapshot(mesh, rig)
    scale = raw["snapshot"].identity["normalization"]["scale"]
    points = np.array(
        [
            AXES[:3, :3] @ np.array(mesh.matrix_world @ v.co) / scale
            for v in mesh.data.vertices
        ]
    )
    face_regions = json.loads((a.fixture / "authoring.json").read_text("utf-8"))[
        "ownership"
    ][mesh.name]
    segments = {
        n: (
            np.array(
                (AXES @ np.array(rig.matrix_world))
                @ np.array((*rig.data.bones[n].head_local, 1))
            )[:3]
            / scale,
            np.array(
                (AXES @ np.array(rig.matrix_world))
                @ np.array((*rig.data.bones[n].tail_local, 1))
            )[:3]
            / scale,
        )
        for n in BONE_REGIONS
        if n != "neck"
    }
    owners = []
    for face, region in zip(mesh.data.polygons, face_regions):
        centroid = np.mean(points[list(face.vertices)], axis=0)
        allowed = sorted(
            n for n, r in BONE_REGIONS.items() if r == region and n != "neck"
        )
        owners.append(
            min(allowed, key=lambda n: segment_distance(centroid, *segments[n]))
        )
    ownership = {
        "schema_version": 1,
        "asset_sha256": ASSET_SHA,
        "source_blend_sha256": BLEND_SHA,
        "source_object": mesh.name,
        "polygon_count": len(owners),
        "face_bones": owners,
        "method": "Explicit source-region restricted nearest native segment, whole polygon centroids, frozen after authoring",
        "bone_regions": BONE_REGIONS,
        "non_contact_helpers": ["neck"],
        "excluded_bones": ["root"],
    }
    dump(a.output / "face-ownership.json", ownership)
    proxies = []
    for name in sorted(BONE_REGIONS):
        offset = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0]
        if name == "neck":
            length = rig.data.bones[name].length
            offset[-2] = length / 2
            scale = raw["snapshot"].identity["normalization"]["scale"]
            shape = {"kind": "capsule", "radius": 0.012 / scale, "height": length}
        else:
            ids = sorted(
                {
                    i
                    for face, owner in zip(mesh.data.polygons, owners)
                    if owner == name
                    for i in face.vertices
                }
            )
            if len(ids) < 4:
                raise ValueError("Insufficient authored surface support for " + name)
            inverse = np.linalg.inv(np.array(raw["world"][raw["indices"][name]]))
            native = (inverse @ np.column_stack((points[ids], np.ones(len(ids)))).T).T[
                :, :3
            ]
            center, shape = fit_hull(native, a.directions, scale, a.adaptive_planes)
            offset[-3:] = center.tolist()
        proxies.append(
            {
                "bone": name,
                "region": BONE_REGIONS[name],
                "role": "non-contact-helper" if name == "neck" else "surface",
                "bone_local_transform": offset,
                "shape": shape,
            }
        )
    doc = {
        "contract": CONTRACT,
        "version": 1,
        "profile_id": f"stytch-doll-distal-owned-kdop{a.directions}-adaptive{a.adaptive_planes}",
        "profile_version": 1,
        "source": raw["snapshot"].identity,
        "frame": FRAME,
        "absence_policy": ABSENCE,
        "excluded_bones": ["root"],
        "proxies": proxies,
        "authoring": {
            "source_blend_sha256": BLEND_SHA,
            "face_ownership_sha256": digest(a.output / "face-ownership.json"),
            "recipe": f"region-owned-native-segment-kdop{a.directions}-adaptive{a.adaptive_planes}-qhull-v1",
        },
    }
    sha = write_new(a.output / "collision-proxies.json", doc, source=raw["snapshot"])
    if (
        before != source_snapshot(mesh, rig)
        or digest(a.fixture / "source.blend") != BLEND_SHA
    ):
        raise ValueError("Collision authoring changed frozen source authority")
    dump(
        a.output / "delivery.json",
        {
            "schema_version": 1,
            "asset_sha256": ASSET_SHA,
            "artifact": "collision-proxies.json",
            "artifact_sha256": sha,
            "authoring_sha256": digest(a.output / "face-ownership.json"),
            "source_blend_sha256": BLEND_SHA,
            "source_unchanged": True,
            "geometry_tool": "SciPy/Qhull HalfspaceIntersection + ConvexHull",
            "scipy_version": scipy.__version__,
            "numpy_version": np.__version__,
            "consumer_admission": False,
            "physics_acceptance": False,
            "visual_acceptance": False,
        },
    )
    print("Authored collision sidecar", sha, "17 bodies; source unchanged", flush=True)


if __name__ == "__main__":
    main()
