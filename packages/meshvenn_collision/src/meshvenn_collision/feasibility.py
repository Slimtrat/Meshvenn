"""Conservative separation certificates before attempting rigid proxy fitting.

A convex proxy whose rest vertices lie within H + radius*ball lies entirely
inside that convex envelope. Any supporting plane of H therefore bounds every
admissible proxy, regardless of vertex budget or the fitter's search strategy.
Frames are supplied by the trusted source adapter, not certificate claims.
"""

import math
from .geometry import dot, number, vector


def union_separation_bound(
    point,
    normals,
    cohorts,
    rest_from_pose,
    *,
    max_rest_excess_m,
    normalization_scale,
    target_gap_m,
    numeric_slack_m=2e-6,
):
    """Certify a lower gap bound for the union of ALL eligible physical bodies.

    point/cohorts/frames are native rig units. The returned bound is in meters.
    This proves infeasibility only for this source, pose, cohort and rest budget;
    it never certifies positive coverage, terrain contact or solver admission.
    """
    point = vector(point)
    radius, scale, target, slack = (
        number(v)
        for v in (max_rest_excess_m, normalization_scale, target_gap_m, numeric_slack_m)
    )
    if radius < 0 or scale <= 0 or target < 0 or slack < 0:
        raise ValueError("Invalid coverage-certificate budgets")
    if (
        not 1 <= len(cohorts) <= 64
        or set(cohorts) != set(normals)
        or set(cohorts) != set(rest_from_pose)
    ):
        raise ValueError("Certificate must include every source surface body")
    bounds = {}
    for bone, points in cohorts.items():
        normal = vector(normals[bone])
        length = math.sqrt(dot(normal, normal))
        if length <= 1e-12 or not points:
            raise ValueError("Missing supporting direction or source cohort")
        normal = tuple(v / length for v in normal)
        m = vector(rest_from_pose[bone], 12)
        axes = [m[i : i + 3] for i in (0, 3, 6)]
        determinant = dot(
            axes[0],
            (
                axes[1][1] * axes[2][2] - axes[1][2] * axes[2][1],
                axes[1][2] * axes[2][0] - axes[1][0] * axes[2][2],
                axes[1][0] * axes[2][1] - axes[1][1] * axes[2][0],
            ),
        )
        if determinant <= 1e-12:
            raise ValueError("Source frame is singular or reflected")
        local = tuple(
            sum(axes[k][j] * point[k] for k in range(3)) + m[9 + j] for j in range(3)
        )
        support = max(dot(normal, vector(v)) for v in points)
        transported_normal = tuple(dot(normal, axis) for axis in axes)
        posed_length = math.sqrt(dot(transported_normal, transported_normal))
        if posed_length <= 1e-12:
            raise ValueError("Source frame is too ill-conditioned for a bound")
        gap = (dot(normal, local) - support - radius / scale) / posed_length * scale
        bounds[bone] = max(0.0, gap - slack)
    bound = min(bounds.values())
    return {
        "union_gap_lower_bound_m": bound,
        "body_gap_lower_bounds_m": bounds,
        "target_gap_m": target,
        "infeasible_for_frozen_envelopes": bound > target,
        "scope": "Necessary geometric bound only; not a positive coverage or physics certificate",
    }
