"""Eight original rounded utility pieces on the existing eight native sockets."""

import math
from mathutils import Vector
from geometry import Model
from gameplay_catalog import definitions


def shell(model, center, radii, bone, material, *, rear=False, cross_power=1.0):
    """Closed curved metal sheet, including a real inner surface and edge walls."""
    vertices = []
    faces = []
    rows, cols = 6, 20
    for inside in (False, True):
        rx, ry, rz = [r - (0.45 if inside else 0) for r in radii]
        for i in range(rows + 1):
            theta = math.radians(12 + 43 * i / rows)
            for j in range(cols + 1):
                phi = math.radians(-72 + 144 * j / cols)
                vertices.append(
                    (
                        center[0]
                        + rx
                        * math.copysign(
                            abs(math.sin(phi)) ** cross_power, math.sin(phi)
                        )
                        * math.cos(theta),
                        center[1]
                        + (1 if rear else -1)
                        * ry
                        * math.cos(phi) ** cross_power
                        * math.cos(theta),
                        center[2] + rz * math.sin(theta),
                    )
                )
    count = (rows + 1) * (cols + 1)
    for offset in (0, count):
        for i in range(rows):
            for j in range(cols):
                a = offset + i * (cols + 1) + j
                face = (a, a + 1, a + cols + 2, a + cols + 1)
                faces.append(tuple(reversed(face)) if bool(offset) ^ rear else face)
    edge = (
        list(range(cols + 1))
        + [i * (cols + 1) + cols for i in range(1, rows + 1)]
        + [rows * (cols + 1) + j for j in range(cols - 1, -1, -1)]
        + [i * (cols + 1) for i in range(rows - 1, 0, -1)]
    )
    for a, b in zip(edge, edge[1:] + edge[:1]):
        face = (a, b, b + count, a + count)
        faces.append(face if rear else tuple(reversed(face)))
    model.add(vertices, faces, bone, material)


def designs(joints, frame):
    models = {d["id"]: Model() for d in definitions()}

    def part(id):
        return models[id]

    hand = Vector(joints["hand.L"])
    claw = part("salvage-claw")
    claw.capsule(hand, hand + Vector((7, 0, 0)), 3.7, "hand.L", 0)
    claw.ring(hand + Vector((0.7, 0, 0)), (1, 0, 0), 3.7, 0.45, "hand.L", 1)
    for side in (-1, 1):
        path = [
            hand + Vector(v)
            for v in (
                (5, -1, side * 3.2),
                (9, -1, side * 5.0),
                (13, -1, side * 4.0),
                (15, -1, side * 1.2),
            )
        ]
        claw.sweep(path, [0.9, 1.0, 0.8, 0.5], "hand.L", 1)
        claw.ellipsoid(path[0], (0.85, 0.85, 0.85), "hand.L", 2)
        claw.capsule(path[-2], path[-1], 0.42, "hand.L", 2)
    hand = Vector(joints["hand.R"])
    mallet = part("impact-mallet")
    center = hand + Vector((-3, -11, -0.5))
    mallet.capsule(hand + Vector((-3, 2, 0)), center, 0.65, "hand.R", 2)
    for t in (0, 1.3, 2.6):
        mallet.ring(hand + Vector((-3, -t, 0)), (0, 1, 0), 0.7, 0.12, "hand.R", 1)
    mallet.ellipsoid(center, (4.8, 2.7, 2.8), "hand.R", 0)
    for side in (-1, 1):
        mallet.ellipsoid(
            center + Vector((side * 4.2, 0, 0)), (0.8, 2.65, 2.7), "hand.R", 1
        )
        mallet.ring(
            center + Vector((side * 3.1, 0, 0)), (1, 0, 0), 2.5, 0.25, "hand.R", 2
        )
    for id, side, width, length in (
        ("trail-sole-l", "L", 6.3, 10.2),
        ("anchor-boot-r", "R", 7.4, 10.2),
    ):
        model = part(id)
        foot = Vector(joints["foot." + side])
        bone = "foot." + side
        center_x = foot.x + (1.25 if side == "L" else -1.1)
        shell(
            model, (center_x, -7.7, 5.2), (width, length, 8.3), bone, 0, cross_power=0.5
        )
        for y in (-10, -4):
            model.sweep(
                (
                    (center_x - width, y, 6),
                    (center_x - width * 0.9, y, 12.5),
                    (center_x + width * 0.9, y, 12.5),
                    (center_x + width, y, 6),
                ),
                (0.3, 0.35, 0.35, 0.3),
                bone,
                1,
            )
        if side == "R":
            for x in (-width, width):
                model.ellipsoid((center_x + x, -7.2, 6.1), (1.2, 6.8, 0.65), bone, 1)
        else:
            for x in (-2.3, 2.3):
                model.capsule(
                    (center_x + (width - 0.4) * (1 if x > 0 else -1), -14, 6.5),
                    (center_x + (width - 0.4) * (1 if x > 0 else -1), -1, 6.5),
                    0.3,
                    bone,
                    1,
                )
    rack = part("haul-rack")
    for x in (-5.8, 5.8):
        rack.sweep(
            ((x, 8, 45), (x, 10, 47), (x, 10, 56), (x * 0.8, 7.8, 58)),
            (0.65, 0.65, 0.65, 0.5),
            "chest",
            1,
        )
        rack.ellipsoid((x, 8.5, 50), (1.15, 1.1, 4.0), "chest", 2)
    for z in (47, 54.5):
        rack.capsule((-5.8, 10, z), (5.8, 10, z), 0.55, "chest", 0)
    rack.sweep(
        ((-4, 10, 46), (-4, 15, 45), (4, 15, 45), (4, 10, 46)), (0.45,) * 4, "chest", 1
    )
    basket = part("loot-basket")
    basket.ellipsoid((0, 12, 31.5), (7, 4.1, 0.7), "spine", 3)
    # Open-rib basket: a real bottom and visible internal negative space.
    for z in (32, 37, 43):
        vertices = []
        faces = []
        for i in range(24):
            a = i * math.tau / 24
            for j in range(8):
                b = j * math.tau / 8
                r = 0.4 * math.cos(b)
                vertices.append(
                    (
                        (7.1 + r) * math.cos(a),
                        12 + (4.2 + r) * math.sin(a),
                        z + 0.4 * math.sin(b),
                    )
                )
        for i in range(24):
            for j in range(8):
                faces.append(
                    (
                        i * 8 + j,
                        ((i + 1) % 24) * 8 + j,
                        ((i + 1) % 24) * 8 + (j + 1) % 8,
                        i * 8 + (j + 1) % 8,
                    )
                )
        basket.add(vertices, faces, "spine", 1)
    for i in range(16):
        angle = i * math.tau / 16
        x, y = 7 * math.cos(angle), 12 + 4.1 * math.sin(angle)
        basket.capsule(
            (x, y, 32), (x * 1.03, 12 + (y - 12) * 1.03, 43), 0.3, "spine", 0
        )
    for x in (-3, 3):
        basket.sweep(
            ((x, 8, 35), (x, 7.5, 43), (x, 8.5, 46)), (0.4, 0.4, 0.35), "spine", 2
        )
    visor = part("visor-guard")
    visor.ellipsoid((0, -12.4, 66), (10.7, 1.1, 1.9), "head", 0)
    for x in (-4.8, 4.8):
        visor.ring((x, -12.5, 61.8), (0, 1, 0), 3.3, 0.5, "head", 1)
    visor.capsule((-1.7, -12.5, 61.8), (1.7, -12.5, 61.8), 0.55, "head", 0)
    for x in (-10.5, 10.5):
        visor.ellipsoid((x, -2, 64), (1.0, 2.2, 2.8), "head", 2)
        visor.ring((x, -4, 64), (0, 1, 0), 1.1, 0.3, "head", 1)
    visor.sweep(
        (
            (-10, -12.0, 65),
            (-5.8, -13.2, 66),
            (0, -13.6, 66),
            (5.8, -13.2, 66),
            (10, -12.0, 65),
        ),
        (0.3,) * 5,
        "head",
        1,
    )
    dorsal = part("dorsal-shell")
    shell(dorsal, (0, 7.8, 51), (9.7, 5.7, 12), "chest", 0, rear=True)
    for x in (-6, 0, 6):
        dorsal.sweep(
            ((x * 0.7, 12.5, 54), (x, 12.0, 57), (x * 0.8, 11, 60)),
            (0.35, 0.38, 0.28),
            "chest",
            1,
        )
    result = definitions()
    for definition in result:
        definition["model"] = models[definition["id"]]
    return result
