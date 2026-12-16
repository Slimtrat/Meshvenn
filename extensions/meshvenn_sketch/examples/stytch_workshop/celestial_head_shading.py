"""Authored smooth porcelain vertex normals; source geometry, skin and original assets stay intact."""

import math
from mathutils import Vector


def smooth_source_normals(obj, passes=12):
    mesh = obj.data
    mesh.update()
    neighbors = [set() for _ in mesh.vertices]
    for edge in mesh.edges:
        a, b = edge.vertices
        neighbors[a].add(b)
        neighbors[b].add(a)
    original = [v.normal.copy().normalized() for v in mesh.vertices]
    normals = original
    for _ in range(passes):
        normals = [
            (
                normal * 0.5
                + sum((normals[j] for j in neighbors[i]), Vector())
                * (0.5 / max(1, len(neighbors[i])))
            ).normalized()
            for i, normal in enumerate(normals)
        ]
    mesh.normals_split_custom_set_from_vertices(normals)
    return dict(
        method="neighbor-averaged-authored-vertex-normals",
        passes=passes,
        max_angle_degrees=max(a.angle(b) for a, b in zip(original, normals))
        * 180
        / math.pi,
        geometry_changed=False,
    )
