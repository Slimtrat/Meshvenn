"""Expressive silhouette-driven volumes extracted by the MeshVenn engine."""

from mathutils import Vector
from geometry import Model
from body_v3_catalog import definitions

BULB = [
    (0, 0.045, 0.045, 0, 0),
    (0.18, 0.20, 0.16, -0.025, 0),
    (0.48, 0.235, 0.19, 0.015, 0.015),
    (0.78, 0.16, 0.14, 0.025, 0),
    (1, 0.055, 0.055, 0, 0),
]
BELL = [
    (0, 0.055, 0.055, 0, 0),
    (0.22, 0.15, 0.13, 0, 0),
    (0.58, 0.235, 0.18, 0.025, -0.02),
    (0.82, 0.22, 0.17, 0.045, -0.01),
    (1, 0.07, 0.07, 0, 0),
]


def add_volume(
    model, engine, label, start, end, sections, bone, material, across=(0, 0, 1)
):
    start, end = Vector(start), Vector(end)
    axis = end - start
    length = axis.length
    w = axis.normalized()
    u = Vector(across)
    u = (u - w * u.dot(w)).normalized()
    v = w.cross(u)
    vertices, faces = engine.loft(label, sections)
    model.add(
        [start + axis * z + (u * x + v * y) * length for x, y, z in vertices],
        faces,
        bone,
        material,
    )


def designs(joints, frame, engine):
    result = definitions()
    for spec in result:
        m = Model()
        upper, lower, distal = spec["native_chain"]
        a, b, c = [Vector(joints[name]) for name in (upper, lower, distal)]
        arm = spec["owner_region"].endswith("arm")
        left = upper.endswith("L")
        across = (0, 0, 1) if arm else (1, 0, 0)
        add_volume(m, engine, spec["id"] + "/upper", a, b, BULB, upper, 0, across)
        add_volume(m, engine, spec["id"] + "/lower", b, c, BELL, lower, 0, across)
        radius = (b - a).length * 0.14
        m.ellipsoid(a, (radius,) * 3, upper, 2)
        m.ellipsoid(b, (radius * 0.95,) * 3, lower, 2)
        # A visible brass hinge pin rather than rings around straight cylinders.
        m.ring(b, (0, 1, 0), radius * 0.76, radius * 0.14, lower, 1)
        if arm:
            side = 1 if left else -1
            end = c + Vector((side * 0.15, 0, 0))
            add_volume(
                m,
                engine,
                spec["id"] + "/palm",
                c + Vector((-side * 0.025, 0, 0)),
                end,
                BULB,
                distal,
                0,
            )
            m.ellipsoid(c, (0.032, 0.032, 0.032), distal, 2)
            m.ring(c, (1, 0, 0), 0.035, 0.006, distal, 1)
            if left:
                for sign in (-1, 1):
                    sections = [
                        (0, 0.06, 0.09, 0, 0),
                        (0.25, 0.095, 0.085, sign * 0.12, 0),
                        (0.58, 0.085, 0.075, sign * 0.19, 0),
                        (0.86, 0.06, 0.06, sign * 0.10, 0),
                        (1, 0.015, 0.025, -sign * 0.06, 0),
                    ]
                    start = c + Vector((0.12, -0.005, sign * 0.026))
                    end = c + Vector((0.34, -0.005, sign * 0.025))
                    add_volume(
                        m,
                        engine,
                        spec["id"] + "/finger" + str(sign),
                        start,
                        end,
                        sections,
                        distal,
                        1,
                    )
                m.ellipsoid(
                    c + Vector((0.08, -0.035, 0)), (0.043, 0.018, 0.035), distal, 2
                )
            else:
                center = c + Vector((-0.155, 0, 0))
                sections = [
                    (0, 0.12, 0.17, 0, 0),
                    (0.12, 0.27, 0.34, 0, 0),
                    (0.28, 0.29, 0.35, 0, 0),
                    (0.72, 0.29, 0.35, 0, 0),
                    (0.88, 0.27, 0.34, 0, 0),
                    (1, 0.12, 0.17, 0, 0),
                ]
                add_volume(
                    m,
                    engine,
                    spec["id"] + "/drum",
                    center + Vector((0, 0.125, 0)),
                    center + Vector((0, -0.125, 0)),
                    sections,
                    distal,
                    0,
                )
                for sign in (-1, 1):
                    m.ring(
                        center + Vector((0, sign * 0.105, 0)),
                        (0, 1, 0),
                        0.062,
                        0.009,
                        distal,
                        1,
                    )
        else:
            wide = not left
            sections = [
                (0, 0.08, 0.08, 0, 0),
                (0.18, 0.20, 0.22, 0, -0.10),
                (0.45, 0.30 if wide else 0.25, 0.23, 0, -0.16),
                (0.72, 0.35 if wide else 0.29, 0.18, 0.02, -0.16),
                (1, 0.035, 0.04, 0, 0),
            ]
            start = Vector((c.x, c.y + 0.03, c.z - 0.025))
            end = Vector((c.x, c.y - 0.31, 0.10))
            add_volume(
                m,
                engine,
                spec["id"] + "/boot",
                start,
                end,
                sections,
                distal,
                0,
                (1, 0, 0),
            )
            sole = [
                (0, 0.025, 0.02, 0, 0),
                (0.15, 0.16, 0.035, 0, 0),
                (0.55, 0.29 if wide else 0.25, 0.035, 0, 0),
                (0.85, 0.28 if wide else 0.23, 0.035, 0, 0),
                (1, 0.025, 0.02, 0, 0),
            ]
            add_volume(
                m,
                engine,
                spec["id"] + "/sole",
                (c.x, c.y + 0.075, 0.025),
                (c.x, c.y - 0.315, 0.025),
                sole,
                distal,
                2,
                (1, 0, 0),
            )
            m.ellipsoid(c, (0.04, 0.04, 0.04), distal, 2)
            m.ring(c, (0, 0, 1), 0.033, 0.006, distal, 1)
            # Brass toe and ankle details keep the cloth-and-workshop language.
            for x in (-0.045, 0.045):
                m.sweep(
                    [
                        (c.x + x, c.y - 0.04, 0.065),
                        (c.x + x, c.y - 0.13, 0.12),
                        (c.x + x, c.y - 0.21, 0.10),
                    ],
                    [0.005, 0.006, 0.004],
                    distal,
                    1,
                    sides=8,
                )
        spec["model"] = m
    return result
