"""Validation math; hull construction belongs to a geometry-tool adapter."""

import math
import struct


def number(x):
    if type(x) not in (int, float) or not math.isfinite(x) or abs(x) > 1e6:
        raise ValueError("Require a bounded finite number")
    return float(x)


def vector(value, count=3):
    if not isinstance(value, (tuple, list)) or len(value) != count:
        raise ValueError("Wrong vector/matrix size")
    return tuple(number(x) for x in value)


def positive_dimension(value):
    value = number(value)
    if value <= 0 or struct.unpack("<f", struct.pack("<f", value))[0] <= 0:
        raise ValueError("Shape dimensions must remain positive in native float32")
    return value


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def rigid(value):
    m = vector(value, 12)
    axes = [m[i : i + 3] for i in (0, 3, 6)]
    if any(
        abs(dot(a, b) - (i == j)) > 2e-5
        for i, a in enumerate(axes)
        for j, b in enumerate(axes)
    ):
        raise ValueError("Proxy transform must have an orthonormal basis")
    if dot(axes[0], cross(axes[1], axes[2])) < 0.99998:
        raise ValueError("Reflected proxy transform")
    return m


def convex(points):
    """Verify a bounded 3D convex point set through a noncoplanar witness.

    This is a point-cloud shape, not an arbitrary supplied triangle mesh. Its
    hull is built by a proven geometry tool, never trusted surface adjacency.
    """
    if not isinstance(points, list) or not 4 <= len(points) <= 256:
        raise ValueError("Convex vertex budget is 4..256")
    p = tuple(vector(v) for v in points)
    if len(set(p)) != len(p):
        raise ValueError("Duplicate convex vertices")
    # Native consumers use float32 geometry. Test its actual representable
    # volume as well; a double-only sliver is not an admissible rigid volume.
    native = tuple(struct.unpack("<3f", struct.pack("<3f", *v)) for v in p)
    if len(set(native)) < 4:
        raise ValueError("Convex volume collapses in native float32")
    witnesses = []
    for vertices in (p, native):
        witnesses.append(_volume_witness(vertices))
    return {"witness_tetrahedron_volume_native_cubed": min(witnesses)}


def _volume_witness(p):
    extent = max(max(v[k] for v in p) - min(v[k] for v in p) for k in range(3))
    if extent <= 1e-7:
        raise ValueError("Degenerate convex extent")
    a = p[0]
    b = max(p, key=lambda x: dot(sub(x, a), sub(x, a)))
    axis = sub(b, a)
    c = max(p, key=lambda x: dot(cross(axis, sub(x, a)), cross(axis, sub(x, a))))
    normal = cross(axis, sub(c, a))
    volume = max(abs(dot(normal, sub(x, a))) / 6 for x in p)
    if volume <= extent**3 * 1e-9:
        raise ValueError("Convex points must span a positive three-dimensional volume")
    return volume
