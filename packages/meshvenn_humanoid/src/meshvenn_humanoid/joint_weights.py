"""Opt-in, owned arm weight authoring with fixed geometry and native joints."""

import math
from .skinning import smooth


def refine_arm_weights(
    points,
    polygons,
    owners,
    weights,
    bones,
    *,
    shoulder_fraction=0.30,
    diffusion_steps=64,
    elbow_half_fraction=0.68,
):
    """Relax shoulder attachments; distribute elbow flexion over a bounded span.

    Whole-face ownership protects shared boundaries and non-arm rows. Distal
    influences at the shoulder are fixed, rather than diffused proximally.
    No pose, renderer, geometry, joint or input container is changed.
    """
    if (
        type(diffusion_steps) is not int
        or not 1 <= diffusion_steps <= 256
        or any(
            type(v) not in (int, float) or not math.isfinite(v)
            for v in (shoulder_fraction, elbow_half_fraction)
        )
        or not 0.20 <= shoulder_fraction <= 0.35
        or not 0.50 <= elbow_half_fraction <= 0.75
        or not points
        or len(weights) != len(points)
        or len(polygons) != len(owners)
    ):
        raise ValueError("Invalid bounded joint-weight authoring policy")
    for point, row in zip(points, weights):
        if (
            len(point) != 3
            or any(not math.isfinite(v) for v in point)
            or not row
            or len(row) > 4
            or any(
                not isinstance(n, str) or not math.isfinite(v) or v <= 0
                for n, v in row.items()
            )
            or not math.isclose(sum(row.values()), 1, abs_tol=1e-6)
        ):
            raise ValueError("Require finite points and normalized four-influence rows")
    incidence = [set() for _ in points]
    neighbors = [set() for _ in points]
    for face, owner in zip(polygons, owners):
        if (
            len(face) < 3
            or len(set(face)) != len(face)
            or any(type(i) is not int or not 0 <= i < len(points) for i in face)
        ):
            raise ValueError("Invalid explicit owned topology")
        for a, b in zip(face, (*face[1:], face[0])):
            incidence[a].add(owner)
            neighbors[a].add(b)
            neighbors[b].add(a)
    result = [dict(row) for row in weights]
    report = {}
    eligible = set()
    for side, role in (("L", "left-arm"), ("R", "right-arm")):
        names = [f"{stem}.{side}" for stem in ("upper_arm", "forearm", "hand")]
        if any(n not in bones for n in names):
            raise ValueError("Missing explicit native three-joint arm chain")
        upper, fore, hand = [bones[n] for n in names]
        lu, lf = math.dist(upper.head, upper.tail), math.dist(fore.head, fore.tail)
        if (
            math.dist(upper.tail, fore.head) > 1e-6
            or math.dist(fore.tail, hand.head) > 1e-6
        ):
            raise ValueError("Disconnected native arm chain")
        axis = [(b - a) / lu for a, b in zip(upper.head, upper.tail)]
        along = [
            sum((p - a) * v for p, a, v in zip(point, upper.head, axis))
            for point in points
        ]
        # Refuse bent/ambiguous rest chains rather than projecting a guessed wrist.
        if sum((b - a) * v for a, b, v in zip(fore.head, fore.tail, axis)) < 0.98 * lf:
            raise ValueError("Require a nearly straight native rest arm")
        exclusive = [i for i, own in enumerate(incidence) if own == {role}]
        shoulder = [i for i in exclusive if along[i] < shoulder_fraction * lu]
        elbow = [
            i for i in exclusive if shoulder_fraction * lu <= along[i] < lu + 0.80 * lf
        ]
        if min(len(shoulder), len(elbow)) < 4:
            raise ValueError("Insufficient owned shoulder/elbow support")
        eligible.update(shoulder + elbow)
        edge_weights = {}
        for i in shoulder:
            ns = sorted(neighbors[i])
            if not ns:
                raise ValueError("Unconnected shoulder support")
            values = [1 / max(math.dist(points[i], points[j]), 1e-8) for j in ns]
            total = sum(values)
            edge_weights[i] = [(j, v / total) for j, v in zip(ns, values)]
        for _ in range(diffusion_steps):
            updates = {}
            for i, edges in edge_weights.items():
                row = {}
                for j, factor in edges:
                    for name, value in result[j].items():
                        row[name] = row.get(name, 0) + factor * value
                updates[i] = row
            for i, row in updates.items():
                result[i] = row
        for i in shoulder:
            locked = {n: weights[i][n] for n in names[1:] if n in weights[i]}
            free = sorted(
                (
                    (n, v)
                    for n, v in result[i].items()
                    if n not in names[1:] and v > 1.01e-4
                ),
                key=lambda nv: (-nv[1], nv[0]),
            )[: 4 - len(locked)]
            total = sum(v for _, v in free)
            mass = 1 - sum(locked.values())
            if total <= 0 or mass <= 0:
                raise ValueError("Unobserved shoulder parent support")
            result[i] = dict(locked, **{n: v / total * mass for n, v in free})
        half = elbow_half_fraction * min(lu, lf)
        for i in elbow:
            row = result[i]
            mass = row.get(names[0], 0) + row.get(names[1], 0)
            if mass == 0:
                continue
            child = smooth(lu - half, lu + half, along[i])
            row.pop(names[0], None)
            row.pop(names[1], None)
            row.update(
                {
                    n: v
                    for n, v in (
                        (names[0], mass * (1 - child)),
                        (names[1], mass * child),
                    )
                    if v > 0
                }
            )
            if len(row) > 4:
                raise ValueError("Elbow split exceeds the native influence bound")
        report[role] = dict(
            shoulder_vertices=len(shoulder),
            elbow_vertices=len(elbow),
            elbow_half_width_m=half,
            changed_vertices=sum(result[i] != weights[i] for i in exclusive),
        )
    protected = set(range(len(points))) - eligible
    if any(result[i] != weights[i] for i in protected):
        raise AssertionError("Weight authoring escaped explicit arm ownership")
    return result, dict(
        algorithm="owned-shoulder-diffusion-elbow-span-v1",
        shoulder_fraction=shoulder_fraction,
        diffusion_steps=diffusion_steps,
        elbow_half_fraction=elbow_half_fraction,
        regions=report,
        protected_rows=len(protected),
        protected_row_changes=0,
        scope="Explicit new skin source; fixed geometry, native rig, shared seams, non-arm rows and distal hands",
    )
