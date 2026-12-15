"""Explicit volumetric arm authoring around a frozen native joint chain."""

import math
from .roundness import arm_sections
from .surface import _dot, _sub, _lerp, _quantile
from .skinning import smooth


def loft_arm_volumes(
    points,
    polygons,
    owners,
    chains,
    *,
    strength=0.85,
    max_displacement=0.045,
    max_front_displacement=0.035,
):
    values = (strength, max_displacement, max_front_displacement)
    if (
        any(type(v) not in (int, float) or not math.isfinite(v) for v in values)
        or not 0.5 <= strength <= 1
        or not 0 < max_displacement <= 0.05
        or not 0 < max_front_displacement <= max_displacement
    ):
        raise ValueError("Invalid bounded volumetric authoring policy")
    frames = arm_sections(points, polygons, owners, chains)
    result = [tuple(p) for p in points]
    regions = {}
    for role, frame in frames.items():
        chain = chains[role]
        upper = math.dist(chain[0].head, chain[0].tail)
        fore = math.dist(chain[1].head, chain[1].tail)
        elbow = upper
        wrist = frame["wrist"]
        peak = max(frame["fade_end"] + 0.005, 0.5 * upper)
        if peak >= elbow:
            raise ValueError("Insufficient exclusive upper-arm span for a native loft")
        radii = [
            dict(s=frame["start"], radius=0.35 * upper),
            dict(s=peak, radius=0.35 * upper),
            dict(s=elbow, radius=0.24 * upper),
            dict(s=elbow + 0.30 * fore, radius=0.28 * fore),
            dict(s=wrist, radius=0.18 * fore),
        ]
        centres = [
            dict(s=0.0, u=0.0, d=0.0),
            dict(
                s=elbow,
                u=chain[1].head[2] - frame["origin"][2],
                d=_dot(_sub(chain[1].head, frame["origin"]), frame["depth"]),
            ),
            dict(
                s=wrist,
                u=chain[1].tail[2] - frame["origin"][2],
                d=_dot(_sub(chain[1].tail, frame["origin"]), frame["depth"]),
            ),
        ]
        changed = []
        for i in frame["exclusive"]:
            s, u, d = frame["coordinates"][i]
            fade = smooth(frame["start"], frame["fade_end"], s) * (
                1 - smooth(wrist - 0.045, wrist, s)
            )
            if fade == 0:
                continue
            sample = frame["sections"]
            nu = (u - _lerp(sample, s, "height_center")) / _lerp(
                sample, s, "height_radius"
            )
            nd = (d - _lerp(sample, s, "center")) / _lerp(sample, s, "depth_radius")
            length = math.hypot(nu, nd)
            if length < 1e-8:
                continue
            radius = _lerp(radii, s, "radius")
            du = strength * fade * (_lerp(centres, s, "u") + radius * nu / length - u)
            dd = (
                strength
                * fade
                * (_lerp(centres, s, "d") + 0.9 * radius * nd / length - d)
            )
            factor = min(
                1.0,
                max_displacement / max(math.hypot(du, dd), 1e-12),
                max_front_displacement / max(abs(du), 1e-12),
            )
            du, dd = du * factor, dd * factor
            if math.hypot(du, dd) > 1e-12:
                result[i] = (
                    points[i][0],
                    points[i][1] + dd * frame["depth"][1],
                    points[i][2] + du,
                )
                changed.append(i)
        sections = []
        for section in frame["sections"]:
            if not frame["fade_end"] <= section["s"] <= wrist - 0.045:
                continue
            ids = section["vertex_ids"]
            zs = [result[i][2] for i in ids]
            ys = [_dot(_sub(result[i], frame["origin"]), frame["depth"]) for i in ids]
            height = _quantile(zs, 0.98) - _quantile(zs, 0.02)
            depth = _quantile(ys, 0.98) - _quantile(ys, 0.02)
            sections.append(
                dict(
                    s=section["s"],
                    height_m=height,
                    depth_m=depth,
                    after_ratio=depth / height,
                )
            )
        regions[role] = dict(
            changed_vertices=len(changed),
            max_displacement_m=max(
                (math.dist(points[i], result[i]) for i in changed), default=0.0
            ),
            max_front_displacement_m=max(
                (abs(points[i][2] - result[i][2]) for i in changed), default=0.0
            ),
            sections=sections,
            native_radii=radii,
        )
    protected = set(range(len(points))) - {
        i
        for f in frames.values()
        for i in f["exclusive"]
        if f["coordinates"][i][0] < f["wrist"]
    }
    if any(result[i] != tuple(points[i]) for i in protected):
        raise AssertionError("Volumetric authoring escaped protected source")
    return result, dict(
        algorithm="owned-native-arm-volume-loft-v5",
        strength=strength,
        max_displacement_m=max_displacement,
        max_front_displacement_m=max_front_displacement,
        protected_position_changes=0,
        protected_vertices=len(protected),
        regions=regions,
        scope="Intentional Y/Z volume and frontal silhouette change around native joints; X, hands, shared seams, other regions, weights, topology, UV and rig preserved",
    )
