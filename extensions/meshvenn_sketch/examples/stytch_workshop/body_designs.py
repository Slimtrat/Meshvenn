"""Four original articulated whole limbs, never a cover over a native limb."""

from mathutils import Vector
from geometry import Model
from body_catalog import definitions
from gameplay_designs import designs as utility_designs


def merge(target, source):
    offset = len(target.vertices)
    target.vertices.extend(source.vertices)
    target.bones.extend(source.bones)
    target.faces.extend(tuple(offset + i for i in f) for f in source.faces)
    target.materials.extend(source.materials)
    target.uvs.extend(source.uvs)


def designs(joints, frame):
    utilities = {d["id"]: d["model"] for d in utility_designs(joints, frame)}
    result = definitions()
    for spec in result:
        model = Model()
        upper, lower, distal = spec["native_chain"]
        start, hinge, end = [Vector(joints[name]) for name in (upper, lower, distal)]
        arm = spec["owner_region"].endswith("arm")
        radius = 2.45 if arm else 2.7
        model.capsule(start, hinge, radius, upper, 0)
        model.ellipsoid(start, (radius * 1.12,) * 3, upper, 2)
        model.ellipsoid(hinge, (radius * 1.14,) * 3, lower, 2)
        model.ring(hinge, (0, 1, 0), radius * 1.03, 0.32, lower, 1)
        model.capsule(hinge, end, radius * 0.86, lower, 0)
        for t in (0.2, 0.78):
            model.ring(
                hinge + (end - hinge) * t, end - hinge, radius * 0.88, 0.3, lower, 1
            )
        if arm:
            merge(
                model,
                utilities["salvage-claw" if upper.endswith("L") else "impact-mallet"],
            )
            if upper.endswith("R"):
                model.ellipsoid(end, (2.1, 2.4, 2.1), distal, 2)
                model.ring(end, end - hinge, 2.1, 0.32, distal, 1)
        else:
            stable = upper.endswith("R")
            width = 4.1 if stable else 3.2
            x = end.x
            # A complete solid foot and sole replace the source foot as well.
            model.ellipsoid((x, -6.8, 6.6), (width, 7.3, 2.5), distal, 0)
            model.ellipsoid(end + Vector((0, -0.8, -2.0)), (2.3, 2.9, 3.8), distal, 2)
            model.ellipsoid((x, -7.7, 4.7), (width, 6.8, 0.65), distal, 2)
            if stable:
                for side in (-1, 1):
                    model.capsule(
                        (x + side * 3.4, -12, 5.5),
                        (x + side * 3.4, -1.5, 5.5),
                        0.7,
                        distal,
                        1,
                    )
            else:
                for y in (-10, -5):
                    model.capsule((x - 2.7, y, 5), (x + 2.7, y, 5), 0.3, distal, 1)
        spec["model"] = model
    return result
