"""Bounded rest-surface rounding from explicit face owners and native arm chains."""

import math
from .skinning import Segment, smooth
from .surface import _dot, _sub, _unit, _quantile, _lerp


def arm_sections(points, polygons, owners, chains):
    if (
        not points
        or len(polygons) != len(owners)
        or len(points) > 200000
        or len(polygons) > 400000
    ):
        raise ValueError("Require bounded source and complete face ownership")
    if any(
        len(p) != 3
        or any(type(v) not in (int, float) or not math.isfinite(v) for v in p)
        for p in points
    ):
        raise ValueError("Require finite source points")
    if set(chains) != {"left-arm", "right-arm"} or any(
        len(c) != 3 or any(not isinstance(s, Segment) for s in c)
        for c in chains.values()
    ):
        raise ValueError("Declare both native three-segment arm chains")
    incidence = [set() for _ in points]
    for face, owner in zip(polygons, owners):
        if (
            not isinstance(owner, str)
            or not owner
            or len(face) < 3
            or any(type(i) is not int or not 0 <= i < len(points) for i in face)
        ):
            raise ValueError("Invalid owned face")
        for i in face:
            incidence[i].add(owner)
    frames = {}
    for role, chain in chains.items():
        if any(math.dist(a.tail, b.head) > 1e-6 for a, b in zip(chain, chain[1:])):
            raise ValueError("Arm joint anchors differ")
        origin = chain[0].head
        axis = _unit(_sub(chain[-1].tail, origin))
        if abs(axis[1]) > 0.25 or abs(axis[2]) > 0.25:
            raise ValueError("Use an upright rest source with horizontal arms")
        depth = (0.0, -math.copysign(1.0, axis[0]), 0.0)
        ids = [i for i, roles in enumerate(incidence) if role in roles]
        shared = [i for i in ids if incidence[i] != {role}]
        if not ids or not shared:
            raise ValueError("Require arm interiors and shared body boundary")
        coords = {
            i: (
                _dot(_sub(points[i], origin), axis),
                points[i][2] - origin[2],
                _dot(_sub(points[i], origin), depth),
            )
            for i in ids
        }
        start = max(coords[i][0] for i in shared)
        fade_end = start + 0.35 * math.dist(chain[0].head, chain[0].tail)
        wrist = _dot(_sub(chain[1].tail, origin), axis)
        if wrist <= fade_end + 0.06:
            raise ValueError("Insufficient owned arm length")
        count = max(2, math.ceil((wrist - start) / 0.025))
        sections = []
        for k in range(count + 1):
            s = start + k * (wrist - start) / count
            sample = [i for i in ids if abs(coords[i][0] - s) <= 0.03]
            if len(sample) < 12:
                continue
            ulo, uhi = (
                _quantile([coords[i][1] for i in sample], q) for q in (0.02, 0.98)
            )
            dlo, dhi = (
                _quantile([coords[i][2] for i in sample], q) for q in (0.02, 0.98)
            )
            if min(uhi - ulo, dhi - dlo) <= 0.005:
                continue
            row = dict(
                s=s,
                height_radius=(uhi - ulo) / 2,
                depth_radius=(dhi - dlo) / 2,
                height_center=(uhi + ulo) / 2,
                center=(dhi + dlo) / 2,
                vertex_ids=sample,
            )
            row["excess85"] = _quantile(
                [
                    max(
                        0.0,
                        ((coords[i][1] - row["height_center"]) / row["height_radius"])
                        ** 2
                        + ((coords[i][2] - row["center"]) / row["depth_radius"]) ** 2
                        - 1,
                    )
                    for i in sample
                ],
                0.85,
            )
            row["activation"] = smooth(0.05, 0.25, row["excess85"])
            sections.append(row)
        if len(sections) < 4:
            raise ValueError("Insufficient cross-section observations")
        frames[role] = dict(
            origin=origin,
            depth=depth,
            coordinates=coords,
            exclusive=[i for i in ids if incidence[i] == {role}],
            start=start,
            fade_end=fade_end,
            wrist=wrist,
            sections=sections,
        )
    return frames


def section_quality(points, frames):
    result = {}
    for role, frame in frames.items():
        rows = []
        for section in frame["sections"]:
            if not frame["fade_end"] <= section["s"] <= frame["wrist"] - 0.045:
                continue
            depths = [
                _dot(_sub(points[i], frame["origin"]), frame["depth"])
                for i in section["vertex_ids"]
            ]
            excess = [
                max(
                    0.0,
                    (
                        (points[i][2] - frame["origin"][2] - section["height_center"])
                        / section["height_radius"]
                    )
                    ** 2
                    + ((d - section["center"]) / section["depth_radius"]) ** 2
                    - 1,
                )
                for i, d in zip(section["vertex_ids"], depths)
            ]
            rows.append(
                dict(
                    s=section["s"],
                    excess85=_quantile(excess, 0.85),
                    depth=(_quantile(depths, 0.98) - _quantile(depths, 0.02)),
                    after_ratio=(_quantile(depths, 0.98) - _quantile(depths, 0.02))
                    / (2 * section["height_radius"]),
                )
            )
        if not rows:
            raise ValueError("No fully observed arm sections")
        result[role] = dict(
            sections=rows, mean_excess85=sum(r["excess85"] for r in rows) / len(rows)
        )
    return result


def round_arm_panels(
    points, polygons, owners, chains, *, strength=0.65, max_displacement=0.02
):
    if (
        any(
            type(x) not in (int, float) or not math.isfinite(x)
            for x in (strength, max_displacement)
        )
        or not 0 <= strength <= 0.75
        or not 0 < max_displacement <= 0.03
    ):
        raise ValueError("Invalid bounded panel-roundness policy")
    frames = arm_sections(points, polygons, owners, chains)
    result = [tuple(p) for p in points]
    changed = {}
    for role, frame in frames.items():
        count = 0
        for i in frame["exclusive"]:
            s, u, d = frame["coordinates"][i]
            fade = smooth(frame["start"], frame["fade_end"], s) * (
                1 - smooth(frame["wrist"] - 0.045, frame["wrist"], s)
            )
            if fade == 0:
                continue
            rows = frame["sections"]
            center = _lerp(rows, s, "center")
            relative_up = (u - _lerp(rows, s, "height_center")) / _lerp(
                rows, s, "height_radius"
            )
            # Fit a smooth section across detected panels, including shallow
            # dents. The odd monotone depth map preserves centre lines, and
            # blending below 1 keeps a positive depth derivative.
            radial_scale = math.sqrt(max(0.16, 1 - relative_up**2))
            radius = _lerp(rows, s, "depth_radius")
            target = (
                radius
                * radial_scale
                * math.tanh(3 * (d - center) / radius)
                / math.tanh(3)
            )
            requested = (
                strength * fade * _lerp(rows, s, "activation") * (target - (d - center))
            )
            delta = max(-max_displacement, min(max_displacement, requested))
            if abs(delta) > 1e-12:
                result[i] = tuple(
                    p + delta * a for p, a in zip(points[i], frame["depth"])
                )
                count += 1
        changed[role] = count
    before, after = section_quality(points, frames), section_quality(result, frames)
    protected = set(range(len(points))) - {
        i
        for frame in frames.values()
        for i in frame["exclusive"]
        if frame["coordinates"][i][0] < frame["wrist"]
    }
    if any(result[i] != tuple(points[i]) for i in protected):
        raise AssertionError("Panel rounding escaped protected source")
    return result, dict(
        algorithm="owned-arm-panel-curvature-v4",
        strength=strength,
        max_displacement_m=max_displacement,
        protected_position_changes=0,
        protected_vertices=len(protected),
        regions={
            role: dict(
                changed_vertices=changed[role],
                before_mean_excess85=before[role]["mean_excess85"],
                after_mean_excess85=after[role]["mean_excess85"],
                sections=after[role]["sections"],
            )
            for role in frames
        },
        scope="Local intentional rest shape; unchanged X/Z, hand vertices, shared seams, weights, topology, rig and UVs",
    )
