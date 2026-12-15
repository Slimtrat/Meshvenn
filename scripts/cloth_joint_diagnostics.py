"""Spatial, finite-pose arm deformation observations for authored sources."""

import json
import numpy as np
from mathutils import Matrix, Vector
from scripts.author_stytch_cloth import api
from scripts.cloth_replay_math import unit
from meshvenn_humanoid.blender import source


def read_surface(path):
    reader = api("implementations.glb_export.modular_gltf")
    g, binary = reader.read_glb(path)
    if len(g.get("skins", [])) != 1:
        raise ValueError("Require one exact native skin")
    names = [g["nodes"][i]["name"] for i in g["skins"][0]["joints"]]
    joint_nodes = g["skins"][0]["joints"]
    parent_nodes = {
        c: i for i, n in enumerate(g["nodes"]) for c in n.get("children", [])
    }
    parents = [
        joint_nodes.index(parent_nodes[i]) if parent_nodes.get(i) in joint_nodes else -1
        for i in joint_nodes
    ]
    frames = source.glb_frames(path)
    spec = g["asset"]["extras"]["meshvenn_modular_character"]["spec"]
    roles = {r["node_name"]: r["role"] for r in spec["regions"]}
    attributes, triangles, owners, offset = {}, [], [], 0
    for node in g["nodes"]:
        if "mesh" not in node:
            continue
        for primitive in g["meshes"][node["mesh"]]["primitives"]:
            attrs = {
                k: np.array(reader.read_accessor(g, binary, v))
                for k, v in primitive["attributes"].items()
            }
            for k, rows in attrs.items():
                attributes.setdefault(k, []).extend(rows)
            tri = np.array(
                reader.read_accessor(g, binary, primitive["indices"])
            ).reshape(-1, 3)
            triangles.extend(tri + offset)
            owners.extend([roles[node["name"]]] * len(tri))
            offset += len(attrs["POSITION"])
    return dict(
        attributes={k: np.array(v) for k, v in attributes.items()},
        triangles=np.array(triangles),
        roles=np.array(owners),
        names=names,
        frames=frames,
        parents=parents,
        node_structure=[
            {k: v for k, v in node.items() if k != "extras"} for node in g["nodes"]
        ],
        inverse_bind=np.array(
            reader.read_accessor(g, binary, g["skins"][0]["inverseBindMatrices"])
        )
        .reshape(-1, 4, 4)
        .transpose(0, 2, 1),
    )


def cohorts(surface):
    """Fixed face ownership and native distance, independent of edited weights."""
    p = surface["attributes"]["POSITION"]
    centres = p[surface["triangles"]].mean(axis=1)
    groups = {}
    for side, role in (("L", "left-arm"), ("R", "right-arm")):
        frames = surface["frames"]
        shoulder, elbow, wrist = [
            np.array(frames[n + "." + side])[:3, 3]
            for n in ("upper_arm", "forearm", "hand")
        ]
        lu, lf = np.linalg.norm(elbow - shoulder), np.linalg.norm(wrist - elbow)
        along = (centres - shoulder) @ ((elbow - shoulder) / lu)
        mask = surface["roles"] == role
        half = 0.36 * min(lu, lf)
        groups[side + "-shoulder"] = mask & (along < 0.30 * lu)
        groups[side + "-upper"] = mask & (along >= 0.30 * lu) & (along < lu - half)
        groups[side + "-elbow"] = mask & (along >= lu - half) & (along < lu + half)
        groups[side + "-forearm"] = (
            mask & (along >= lu + half) & (along < lu + 0.80 * lf)
        )
        groups[side + "-hand"] = mask & (along >= lu + 0.80 * lf)
    if any(v.sum() < 4 for v in groups.values()):
        raise ValueError("Missing fixed anatomical diagnostic cohort")
    return groups


def probe_palettes(surface, *, fresh=False):
    """Public probes; fresh grid is distinct from the 72-frame development clip."""
    names, frames = surface["names"], surface["frames"]
    if fresh:
        specs = [
            (s, e, tw)
            for s in (5, 30, 55, 70)
            for e in (15, 35, 55, 75, 90)
            for tw in (-20, 0, 20)
        ]
    else:
        import math

        specs = []
        for i in range(72):
            phase = i * 3 / 72
            segment = int(phase)
            t = phase - segment
            pulse = math.sin(math.pi * t) ** 2
            specs.append(
                (
                    20 + (15 if segment == 1 else 40) * pulse,
                    (
                        0
                        if segment == 0
                        else (
                            90 * pulse
                            if segment == 1
                            else 60 * math.sin(math.tau * t) ** 2
                        )
                    ),
                    0,
                )
            )
    result = {}
    for i, (shoulder, elbow, twist) in enumerate(specs):
        palette = np.tile(np.eye(4), (len(names), 1, 1))
        for side, sign in (("L", 1), ("R", -1)):

            def rotate(stem, degrees, axis):
                pivot = Vector(np.array(frames[stem + "." + side])[:3, 3])
                return (
                    Matrix.Translation(pivot)
                    @ Matrix.Rotation(np.radians(-sign * degrees), 4, axis)
                    @ Matrix.Translation(-pivot)
                )

            parent = rotate("upper_arm", shoulder, "Z") @ rotate(
                "upper_arm", twist, "X"
            )
            distal = parent @ rotate("forearm", elbow, "Z")
            palette[names.index("upper_arm." + side)] = np.array(parent)
            for stem in ("forearm", "hand"):
                palette[names.index(stem + "." + side)] = np.array(distal)
        result[f'{"grid" if fresh else "motion"}-{i:03d}'] = palette
    return result


def measure(surface, palettes, *, dense_weights=None):
    attrs = surface["attributes"]
    p, n = attrs["POSITION"], attrs["NORMAL"]
    triangles = surface["triangles"]
    groups = cohorts(surface)
    if dense_weights is None:
        dense_weights = np.zeros((len(p), len(surface["names"])))
        np.add.at(
            dense_weights,
            (np.arange(len(p))[:, None], attrs["JOINTS_0"].astype(int)),
            attrs["WEIGHTS_0"],
        )
    if (
        dense_weights.shape != (len(p), len(surface["names"]))
        or not np.isfinite(dense_weights).all()
        or dense_weights.min() < 0
        or np.max(abs(dense_weights.sum(axis=1) - 1)) > 2e-6
        or not palettes
    ):
        raise ValueError("Invalid finite diagnostic skin/pose set")
    cross = np.cross(
        p[triangles[:, 1]] - p[triangles[:, 0]], p[triangles[:, 2]] - p[triangles[:, 0]]
    )
    rest_area = np.linalg.norm(cross, axis=1)
    if rest_area.min() <= 1e-14:
        raise ValueError("Degenerate rest triangle cannot support area retention")
    rest_dot = np.sum(unit(cross) * unit(n[triangles].mean(axis=1)), axis=1)
    homogeneous = np.column_stack((p, np.ones(len(p))))
    records = {k: [] for k in groups}
    for label, palette in palettes.items():
        if (
            palette.shape != (len(surface["names"]), 4, 4)
            or not np.isfinite(palette).all()
        ):
            raise ValueError("Invalid native diagnostic palette")
        blend = np.einsum("nk,kij->nij", dense_weights, palette)
        posed = np.einsum("nij,nj->ni", blend, homogeneous)[:, :3]
        normal = unit(np.einsum("nij,nj->ni", blend[:, :3, :3], n))
        cross = np.cross(
            posed[triangles[:, 1]] - posed[triangles[:, 0]],
            posed[triangles[:, 2]] - posed[triangles[:, 0]],
        )
        area = np.linalg.norm(cross, axis=1) / rest_area
        dot = np.sum(unit(cross) * unit(normal[triangles].mean(axis=1)), axis=1)
        angle = np.degrees(np.arccos(np.clip(dot, -1, 1)))
        for name, mask in groups.items():
            negative = mask & (dot < 0) & (rest_dot >= 0)
            records[name].append(
                dict(
                    pose=label,
                    new_facing_negative=int(negative.sum()),
                    area_p01=float(np.quantile(area[mask], 0.01)),
                    area_p99=float(np.quantile(area[mask], 0.99)),
                    angle_p95_deg=float(np.quantile(angle[mask], 0.95)),
                )
            )
    return {
        name: dict(
            triangle_count=int(groups[name].sum()),
            rest_facing_negative=int((groups[name] & (rest_dot < 0)).sum()),
            new_facing_negative_sum=sum(r["new_facing_negative"] for r in rows),
            min_area_p01=min(r["area_p01"] for r in rows),
            max_area_p99=max(r["area_p99"] for r in rows),
            max_angle_p95_deg=max(r["angle_p95_deg"] for r in rows),
            poses=rows,
        )
        for name, rows in records.items()
    }


def compare(reference, candidate):
    """Frozen finite-pose gates; native rigid/protected constraints run separately."""
    checks = {}
    for side in ("L", "R"):
        a, b = reference[side + "-shoulder"], candidate[side + "-shoulder"]
        checks[side + "-shoulder-area"] = b["min_area_p01"] >= max(
            0.30, a["min_area_p01"]
        )
        checks[side + "-shoulder-normals"] = (
            b["max_angle_p95_deg"] <= 0.75 * a["max_angle_p95_deg"]
        )
        checks[side + "-shoulder-facing"] = (
            b["new_facing_negative_sum"] <= a["new_facing_negative_sum"]
        )
        a, b = reference[side + "-elbow"], candidate[side + "-elbow"]
        checks[side + "-elbow-area"] = b["min_area_p01"] >= max(
            0.20, 1.25 * a["min_area_p01"]
        )
        checks[side + "-elbow-normals"] = (
            b["max_angle_p95_deg"] <= a["max_angle_p95_deg"] + 0.1
        )
        checks[side + "-elbow-facing"] = (
            b["new_facing_negative_sum"] <= a["new_facing_negative_sum"]
        )
    return dict(
        passed=all(checks.values()),
        checks=checks,
        scope="Finite producer probes. Area is local surface retention, not enclosed volume; facing/normal diagnostics do not certify triangle inversion or consumer/art admission.",
    )
