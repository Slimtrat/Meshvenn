"""Opt-in source authoring of arm cross sections, independent of engine/skin.

Whole-face anatomical ownership and native arm segments are explicit inputs.
This changes geometry intentionally; it is not LOD fidelity or an anatomical
reconstruction claim. Shared boundaries and all non-arm vertices are protected.
"""

from __future__ import annotations

import math
from .skinning import Segment, smooth


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _unit(a):
    length = math.sqrt(_dot(a, a))
    if length <= 1e-10:
        raise ValueError("Degenerate arm authoring frame")
    return tuple(x / length for x in a)


def _quantile(values, q):
    values = sorted(values)
    x = q * (len(values) - 1)
    a = int(x)
    return values[a] * (1 - x + a) + values[min(a + 1, len(values) - 1)] * (x - a)


def _lerp(samples, s, key):
    if s <= samples[0]["s"]:
        return samples[0][key]
    for a, b in zip(samples, samples[1:]):
        if s <= b["s"]:
            t = smooth(a["s"], b["s"], s)
            return (1 - t) * a[key] + t * b[key]
    return samples[-1][key]


def round_arm_sections(
    points,
    polygons,
    owners,
    chains,
    *,
    target_ratio=1.1,
    section_width=0.06,
    section_step=0.025,
    min_section_points=12,
    contour_strength=0.0,
    max_displacement=0.10,
):
    """Reduce excessive depth relative to observed height, never inflate a tube.

    Native source world-up is Z. The transverse depth axis has zero Z component,
    preserving height. A shoulder fade starts beyond the frozen body boundary.
    The aspect target is an authoring choice, not inferred image ground truth.
    """
    numeric = (
        target_ratio,
        section_width,
        section_step,
        contour_strength,
        max_displacement,
    )
    if any(type(v) not in (int, float) or not math.isfinite(v) for v in numeric):
        raise ValueError("Require finite numeric surface policy")
    if type(min_section_points) is not int or not 4 <= min_section_points <= 512:
        raise ValueError("Invalid section sampling bound")
    if (
        not 1 <= target_ratio <= 1.5
        or not 0.02 <= section_width <= 0.15
        or not 0.01 <= section_step <= 0.10
    ):
        raise ValueError("Invalid bounded surface authoring policy")
    if not 0 <= contour_strength <= 0.75 or not 0.01 <= max_displacement <= 0.15:
        raise ValueError("Invalid contour authoring policy")
    if (
        len(polygons) != len(owners)
        or not points
        or any(len(p) != 3 or any(not math.isfinite(v) for v in p) for p in points)
    ):
        raise ValueError("Require finite points and complete whole-face ownership")
    if (
        len(points) > 200000
        or len(polygons) > 400000
        or any(not isinstance(o, str) or not o for o in owners)
    ):
        raise ValueError("Invalid or unbounded source surface")
    if set(chains) != {"left-arm", "right-arm"} or any(
        len(chain) != 3 or any(not isinstance(segment, Segment) for segment in chain)
        for chain in chains.values()
    ):
        raise ValueError("Declare both native three-segment arm chains")
    if any(
        math.dist(a.tail, b.head) > 1e-6
        for chain in chains.values()
        for a, b in zip(chain, chain[1:])
    ):
        raise ValueError("Native arm segments do not share their joint anchors")
    incidence = [set() for _ in points]
    for polygon, owner in zip(polygons, owners):
        if len(polygon) < 3 or any(
            type(i) is not int or not 0 <= i < len(points) for i in polygon
        ):
            raise ValueError("Invalid owned polygon")
        for i in polygon:
            incidence[i].add(owner)
    result = [tuple(p) for p in points]
    regions = {}
    for role, chain in chains.items():
        origin = chain[0].head
        axis = _unit(_sub(chain[-1].tail, origin))
        # Source front is -Y, up is Z. Author only front/back depth so the
        # original front projection is exact, even for slightly tilted bones.
        depth = (0.0, -math.copysign(1.0, axis[0]), 0.0)
        up = (0.0, 0.0, 1.0)
        if abs(axis[2]) > 0.25 or abs(axis[1]) > 0.25:
            raise ValueError(
                "Use an upright rest source with approximately horizontal arms"
            )
        eligible = [i for i, roles in enumerate(incidence) if role in roles]
        exclusive = [i for i in eligible if incidence[i] == {role}]
        shared = [i for i in eligible if incidence[i] != {role}]
        if not exclusive or not shared:
            raise ValueError(
                "Require authored arm interiors and shared body boundaries"
            )
        coordinates = {
            i: (
                _dot(_sub(points[i], origin), axis),
                _dot(_sub(points[i], origin), up),
                _dot(_sub(points[i], origin), depth),
            )
            for i in eligible
        }
        start = max(coordinates[i][0] for i in shared)
        end = start + 0.35 * math.dist(chain[0].head, chain[0].tail)
        maximum = max(coordinates[i][0] for i in eligible)
        sections = []
        count = max(2, math.ceil((maximum - start) / section_step))
        for k in range(count + 1):
            s = start + k * (maximum - start) / count
            ids = [
                i for i in eligible if abs(coordinates[i][0] - s) <= section_width / 2
            ]
            if len(ids) < min_section_points:
                continue
            low_up, high_up = (
                _quantile([coordinates[i][1] for i in ids], q) for q in (0.02, 0.98)
            )
            height = high_up - low_up
            lo, hi = (
                _quantile([coordinates[i][2] for i in ids], q) for q in (0.02, 0.98)
            )
            if height <= 0.005 or hi - lo <= 0.005:
                continue
            panel = [
                coordinates[i][1]
                for i in ids
                if abs(coordinates[i][2] - (hi + lo) / 2) > 0.45 * (hi - lo)
            ]
            panel_fraction = (
                (_quantile(panel, 0.97) - _quantile(panel, 0.03)) / height
                if len(panel) >= 4
                else 0.0
            )
            sections.append(
                dict(
                    s=s,
                    height=height,
                    height_center=(high_up + low_up) / 2,
                    panel_fraction=panel_fraction,
                    depth=hi - lo,
                    center=(hi + lo) / 2,
                    factor=min(1.0, target_ratio * height / (hi - lo)),
                    vertex_ids=ids,
                )
            )
        if len(sections) < 4:
            raise ValueError("Insufficient geometric section support")
        changed = []
        for i in exclusive:
            s, u, d = coordinates[i]
            fade = smooth(start, end, s)
            factor = 1 - fade * (1 - _lerp(sections, s, "factor"))
            center = _lerp(sections, s, "center")
            relative_up = abs(u - _lerp(sections, s, "height_center")) / (
                0.5 * _lerp(sections, s, "height")
            )
            panel_activation = smooth(
                0.4, 0.7, _lerp(sections, s, "panel_fraction")
            ) * smooth(
                1.3, 1.8, _lerp(sections, s, "depth") / _lerp(sections, s, "height")
            )
            contour = 1 - contour_strength * fade * panel_activation * smooth(
                0.0, 1.0, relative_up
            )
            delta = max(
                -max_displacement,
                min(max_displacement, (d - center) * (factor * contour - 1)),
            )
            if abs(delta) > 1e-12:
                result[i] = tuple(p + delta * a for p, a in zip(points[i], depth))
                changed.append(i)
        measurements = []
        for section in sections:
            if section["s"] < end or section["s"] > maximum - section_width / 2:
                continue
            values = [
                _dot(_sub(result[i], origin), depth) for i in section["vertex_ids"]
            ]
            after = _quantile(values, 0.98) - _quantile(values, 0.02)
            after_center = (_quantile(values, 0.98) + _quantile(values, 0.02)) / 2
            panel = [
                _dot(_sub(result[i], origin), up)
                for i in section["vertex_ids"]
                if abs(_dot(_sub(result[i], origin), depth) - after_center)
                > 0.45 * after
            ]
            after_panel = (
                (_quantile(panel, 0.97) - _quantile(panel, 0.03)) / section["height"]
                if len(panel) >= 4
                else 0.0
            )
            measurements.append(
                dict(
                    s=section["s"],
                    before_ratio=section["depth"] / section["height"],
                    after_ratio=after / section["height"],
                    before_panel_height_fraction=section["panel_fraction"],
                    after_panel_height_fraction=after_panel,
                )
            )
        regions[role] = dict(
            changed_vertices=len(changed),
            shared_vertices_protected=len(shared),
            shoulder_fade_m=[start, end],
            sections=measurements,
            max_displacement_m=max(
                (math.dist(points[i], result[i]) for i in changed), default=0.0
            ),
        )
    protected = [
        i
        for i, roles in enumerate(incidence)
        if roles not in ({"left-arm"}, {"right-arm"})
    ]
    if any(result[i] != tuple(points[i]) for i in protected):
        raise AssertionError("Surface authoring changed a protected vertex")
    return result, dict(
        algorithm="owned-arm-depth-contour-authoring-v3",
        target_ratio=target_ratio,
        contour_strength=contour_strength,
        max_displacement_m=max_displacement,
        section_width_m=section_width,
        section_step_m=section_step,
        protected_vertices=len(protected),
        protected_position_changes=0,
        regions=regions,
        scope="Intentional source shape authoring, no weight/rig/UV edits; not camera-calibrated reconstruction or consumer admission",
    )
