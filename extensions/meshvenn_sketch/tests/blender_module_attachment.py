"""Guard image-derived part attachment, not merely closed isolated solids."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

p = argparse.ArgumentParser()
p.add_argument("--pack", type=Path, required=True)
p.add_argument("--output", type=Path, required=True)
p.add_argument("--negative-control", action="store_true")
a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
a.output.mkdir(parents=True, exist_ok=False)
pack = json.loads((a.pack / "pack.json").read_bytes())
assert pack["pack_id"] == "stytch-imagegen-harvest-v1"
bpy.ops.wm.open_mainfile(filepath=str(a.pack / "source.blend"), use_scripts=False)
models = {
    json.loads(o["meshvenn_workshop_module"])["id"]: o
    for o in bpy.context.scene.objects
    if "meshvenn_workshop_module" in o
}
reports = []
for spec in pack["modules"]:
    obj = models[spec["id"]]
    mesh = obj.data
    neighbors = [set() for _ in mesh.vertices]
    for edge in mesh.edges:
        x, y = edge.vertices
        neighbors[x].add(y)
        neighbors[y].add(x)
    groups = []
    remaining = set(range(len(mesh.vertices)))
    while remaining:
        seed = remaining.pop()
        group = {seed}
        front = [seed]
        while front:
            for v in neighbors[front.pop()]:
                if v in remaining:
                    remaining.remove(v)
                    group.add(v)
                    front.append(v)
        groups.append(group)
    pieces = []
    for index, group in enumerate(groups):
        indices = sorted(group)
        mapping = {v: i for i, v in enumerate(indices)}
        points = [obj.matrix_world @ mesh.vertices[v].co for v in indices]
        if a.negative_control and not reports and index == 0:
            points = [p + Vector((2.0, 0, 0)) for p in points]
        faces = [
            tuple(mapping[v] for v in f.vertices)
            for f in mesh.polygons
            if f.vertices[0] in group
        ]
        volume = (
            sum(
                points[f[0]].dot(points[f[i]].cross(points[f[i + 1]]))
                for f in faces
                for i in range(1, len(f) - 1)
            )
            / 6
        )
        if volume < 0:
            faces = [tuple(reversed(f)) for f in faces]
        tree = BVHTree.FromPolygons(points, faces)
        bounds = [
            (min(p[i] for p in points), max(p[i] for p in points)) for i in range(3)
        ]
        pieces.append(dict(points=points, tree=tree, bounds=bounds, volume=abs(volume)))
    graph = [set() for _ in pieces]
    for i, first in enumerate(pieces):
        for j in range(i):
            second = pieces[j]
            if any(
                max(a[0], b[0]) > min(a[1], b[1]) + 0.003
                for a, b in zip(first["bounds"], second["bounds"])
            ):
                continue
            touching = bool(first["tree"].overlap(second["tree"]))
            if not touching:
                for one, two in ((first, second), (second, first)):
                    for point in one["points"]:
                        q, normal, _, distance = two["tree"].find_nearest(point)
                        if q is not None and (
                            distance <= 0.003 or (point - q).dot(normal) < 0
                        ):
                            touching = True
                            break
                    if touching:
                        break
            if touching:
                graph[i].add(j)
                graph[j].add(i)
    reached = {0}
    front = [0]
    while front:
        for j in graph[front.pop()] - reached:
            reached.add(j)
            front.append(j)
    reports.append(
        dict(
            id=spec["id"],
            sha256=spec["skinned"]["sha256"],
            components=len(pieces),
            attached_components=len(reached),
            passed=len(reached) == len(pieces),
            unattached=[
                dict(index=i, bounds=p["bounds"], volume=p["volume"])
                for i, p in enumerate(pieces)
                if i not in reached
            ],
        )
    )
report = dict(
    schema_version=1,
    source_sha256=hashlib.sha256((a.pack / "source.blend").read_bytes()).hexdigest(),
    attachment_tolerance_m=0.003,
    synthetic_control=a.negative_control,
    modules=reports,
    passed=all(r["passed"] for r in reports),
    scope="Closed-component intersection, containment or <=3mm proximity graph in the rest assembly; visual attachment only, no physics/contact/union-volume certificate",
)
(a.output / "style-validation.json").write_text(
    json.dumps(report, indent=2) + "\n", encoding="utf-8"
)
if not a.negative_control:
    (a.pack / "style-validation.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
print(
    "STYLE",
    [
        (r["id"], r["attached_components"], r["components"], r["unattached"])
        for r in reports
    ],
    flush=True,
)
if not report["passed"]:
    raise ValueError("Detached visible component in the image-derived assembly")
